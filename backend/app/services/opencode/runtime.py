"""Private JSON-lines transport. Only the trusted Python worker can contact inference."""
import asyncio
import base64
import contextlib
import json
import re
import subprocess

import httpx

from app.core.config import settings
from app.agents.llm.free import observe, reserve
from app.agents.llm.base import LLMError, LLMRateLimitError


class ExecutionError(RuntimeError):
    """Only constant, public-safe codes cross the workflow/API boundary."""


class Cancelled(ExecutionError):
    pass


TOOLS = {"read", "edit", "write"}
ERRORS = {"relay_failed", "startup_failed", "session_failed", "stream_failed",
          "model_failed", "invalid_output", "worker_failed"}


def limits(provider):
    if provider.name not in {"opencode_zen", "openrouter", "nvidia"}:
        raise ExecutionError("unsupported_provider")
    if not provider.api_key:
        raise ExecutionError("provider_auth")
    url = httpx.URL(provider.base_url)
    if url.scheme != "https" or not url.host or url.userinfo or url.query or url.fragment:
        raise ExecutionError("invalid_provider_url")
    configured = settings.opencode_models.get(f"{provider.name}/{provider.model}")
    if not configured or not 256 <= configured[1] < configured[0] <= 10_000_000:
        raise ExecutionError("unverified_model")
    return configured[0], min(configured[1], settings.llm_codegen_max_tokens)


async def relay(client, provider, body, send, report):
    # Do not forward arbitrary parameters, authorization, headers, URLs or model choices.
    if not isinstance(body, dict) or not isinstance(body.get("messages"), list) or not body.get("stream"):
        raise ExecutionError("invalid_request")
    tools = [t for t in body.get("tools", []) if t.get("function", {}).get("name") in TOOLS]
    if not tools:
        raise ExecutionError("missing_tools")
    _, output = limits(provider)
    data = {"model": provider.model, "messages": body["messages"], "tools": tools,
            "stream": True, "max_tokens": output}
    headers = {"Authorization": "Bearer " + provider.api_key}
    if provider.name == "openrouter":
        headers.update({"HTTP-Referer": settings.openrouter_referer, "X-Title": "AgentForge"})
        data["provider"] = {"require_parameters": True}

    # Only retry explicit rejections and connect failures before any response.
    retries = min(3, max(0, settings.llm_max_retries))
    for attempt in range(retries + 1):
        delay = 2 ** attempt
        try:
            if settings.llm_free_only:
                try:
                    await asyncio.to_thread(reserve, provider.name, provider.model,
                                            provider.base_url + "/chat/completions", headers, data)
                except LLMRateLimitError:
                    raise ExecutionError("provider_quota_exhausted") from None
                except LLMError:
                    raise ExecutionError("free_policy_or_quota_blocked") from None
            async with client.stream("POST", provider.base_url + "/chat/completions",
                                     headers=headers, json=data) as response:
                code = response.status_code
                if settings.llm_free_only:
                    try:
                        reset = await asyncio.to_thread(observe, provider.name, response.headers)
                    except LLMError:
                        raise ExecutionError("quota_store_failed") from None
                    if reset and code == 429:
                        raise ExecutionError("provider_quota_exhausted")
                if code == 200:
                    if "text/event-stream" not in response.headers.get("content-type", ""):
                        raise ExecutionError("provider_not_streaming")
                    size = 0
                    pending = bytearray()
                    done = False
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > 8_000_000:
                            raise ExecutionError("provider_response_limit")
                        pending.extend(chunk)
                        # A provider can return an error event after HTTP 200. A
                        # marker inside model text is not a clean stream ending.
                        lines = pending.split(b"\n")
                        pending = lines.pop()
                        for line in lines:
                            if not line.startswith(b"data:"):
                                continue
                            payload = line[5:].strip()
                            if payload == b"[DONE]":
                                done = True
                            elif payload:
                                try:
                                    frame = json.loads(payload)
                                except ValueError:
                                    raise ExecutionError("provider_stream_interrupted") from None
                                if done or not isinstance(frame, dict) or frame.get("error"):
                                    raise ExecutionError("model_failed")
                                reasons = {str(choice.get("finish_reason")).lower()
                                           for choice in frame.get("choices", [])}
                                if reasons & {"length", "max_tokens", "max_output_tokens"}:
                                    raise ExecutionError("provider_output_truncated")
                                if reasons & {"error", "content_filter"}:
                                    raise ExecutionError("model_failed")
                        await send({"type": "chunk", "data": base64.b64encode(chunk).decode()})
                    if not done:
                        raise ExecutionError("provider_stream_interrupted")
                    await send({"type": "end"})
                    return
                if code in (401, 403):
                    raise ExecutionError("provider_auth")
                if code not in (429, 503):
                    raise ExecutionError("model_rejected" if code in (400, 404, 413, 422) else "provider_failed")
                error = "rate_limited" if code == 429 else "provider_unavailable"
                retry_after = response.headers.get("retry-after", "")
                if retry_after:
                    if not re.fullmatch(r"[0-9]{1,2}", retry_after) or int(retry_after) > 30:
                        raise ExecutionError(error)
                    delay = max(delay, int(retry_after))
        except (httpx.ConnectError, httpx.ConnectTimeout):
            error = "provider_unreachable"
        except httpx.TimeoutException:
            raise ExecutionError("provider_timeout") from None
        except httpx.HTTPError:
            raise ExecutionError("provider_stream_interrupted") from None
        if attempt == retries:
            raise ExecutionError(error)
        report("retry", reason=error)
        await asyncio.sleep(delay)


def command(name):
    return [
        "docker", "run", "--rm", "--pull=never", "--name", name, "--network", "none",
        "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--pids-limit=160", "--memory=1g", "--cpus=1", "--user", "1000:1000",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m,mode=1777", "--log-driver=none",
        "-i", settings.opencode_image,
    ]


def cleanup(name):
    if not re.fullmatch(r"af-oc-[0-9a-f]{32}", name):
        raise ExecutionError("invalid_workspace")
    try:
        result = subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return not result.returncode or b"No such container" in result.stderr


async def relay_with_backup(client, provider, body, send, report, request, calls):
    """Only the first prompt, explicitly rejected before receiving any model output, may move."""
    try:
        await relay(client, provider, body, send, report)
        return provider
    except ExecutionError as exc:
        if (not settings.llm_free_only or calls != 1 or
                str(exc) not in {"rate_limited", "provider_unavailable", "provider_unreachable",
                                 "provider_quota_exhausted"}):
            raise
        for backup in getattr(provider, "sdk_backups", []):
            try:
                context, output = limits(backup)
            except ExecutionError:
                continue
            if context < request["context"] or output < request["output"]:
                continue
            if str(exc) == "provider_quota_exhausted" and backup.name == provider.name:
                continue
            report("retry", reason=str(exc), next_provider=backup.name, next_model=backup.model)
            await relay(client, backup, body, send, report)
            return backup
        raise


async def exchange(process, request, provider, report, transport):
    async def send(frame):
        process.stdin.write(json.dumps(frame, ensure_ascii=False).encode() + b"\n")
        await process.stdin.drain()

    await send(request)
    session = None
    calls = 0
    async with httpx.AsyncClient(transport=transport, timeout=settings.llm_timeout,
                                 follow_redirects=False, trust_env=False) as client:
        for _ in range(512):
            line = await process.stdout.readline()
            if not line:
                raise ExecutionError("worker_disconnected" if session else "startup_failed")
            message = json.loads(line)
            kind = message["type"]
            if kind == "error":
                code = message.get("code")
                raise ExecutionError(code if code in ERRORS else "worker_failed")
            if not session:
                if kind != "session" or not re.fullmatch(r"ses_[a-zA-Z0-9_-]{1,120}", message["sessionID"]):
                    raise ExecutionError("session_failed")
                session = message["sessionID"]
                report("session", session_id=session)
            elif kind == "chat":
                calls += 1
                if calls > settings.opencode_max_calls:
                    raise ExecutionError("call_limit")
                report("inference", calls=calls)
                provider = await relay_with_backup(client, provider, message["body"], send, report,
                                                   request, calls)
            elif kind == "tool":
                if message.get("tool") not in TOOLS or message.get("state") not in {"started", "success", "failed"}:
                    raise ExecutionError("unexpected_tool")
                report("tool", tool=message["tool"], state=message["state"])
            elif kind == "permission":
                report("waiting_for_permission")
                raise ExecutionError("permission_denied")
            elif kind == "result" and calls:
                if await process.stdout.read(1) or await process.wait():
                    raise ExecutionError("unclean_shutdown")
                return message["files"]
            else:
                raise ExecutionError("invalid_protocol")
    raise ExecutionError("event_limit")


async def execute(name, request, provider, report, check, transport=None):
    """Poll the lease during startup, streaming, inference and backoff."""
    process = None
    task = None
    try:
        async with asyncio.timeout(settings.opencode_timeout):
            process = await asyncio.create_subprocess_exec(
                *command(name), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=12_000_000,
            )
            task = asyncio.create_task(exchange(process, request, provider, report, transport))
            while not task.done():
                await asyncio.wait({task}, timeout=0.5)
                check()
            return task.result()
    except TimeoutError:
        raise ExecutionError("execution_timeout") from None
    except OSError:
        raise ExecutionError("worker_disconnected" if process else "startup_failed") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ExecutionError("invalid_protocol") from None
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if process and process.returncode is None:
            process.stdin.close()
            if not await asyncio.to_thread(cleanup, name):
                report("cleanup_failed")
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(process.communicate(), 3)
