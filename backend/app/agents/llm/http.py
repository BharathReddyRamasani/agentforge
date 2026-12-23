"""Shared HTTP transport for OpenAI-compatible providers.

Timeouts, bounded retries with exponential backoff + jitter on 429/5xx/network
errors, and normalized errors. An httpx client (or transport) can be injected for
tests — production paths always use real network I/O with a timeout.
"""

import asyncio
from contextvars import ContextVar
import random
import time

import httpx

from app.agents.llm.free import observe, reserve
from app.agents.llm.resilience import circuits, retry_after
from app.agents.llm.base import LLMAPIError, LLMModelUnavailableError, LLMTimeoutError, normalize_http_error


job_charge = ContextVar("job_charge", default=None)
pool_call = ContextVar("pool_call", default=False)
pool_slots = ContextVar("pool_slots", default=1)
local_elapsed = ContextVar("local_elapsed", default=0.0)
pool_deadline = ContextVar("pool_deadline", default=None)


async def _bounded_post(url, headers, payload, timeout, deadline, *, trust_env=True):
    """Cancel the entire exchange even when the server keeps sending partial data."""
    async def exchange():
        async with httpx.AsyncClient(trust_env=trust_env, timeout=httpx.Timeout(timeout, connect=min(10.0, timeout))) as client:
            return await client.post(url, headers=headers, json=payload)

    from app.orchestrator.cancellation import active, check

    # Cancel the actual socket task and await client cleanup before the worker
    # acknowledges the lease. A cancelled call must never trigger fallback.
    end = min(deadline, time.monotonic() + timeout)
    request = asyncio.create_task(exchange())
    try:
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise httpx.ReadTimeout("Model request deadline reached")
            interval = min(remaining, 0.5) if active.get() else remaining
            done, _ = await asyncio.wait({request}, timeout=interval)
            check()
            if done:
                return request.result()
    finally:
        request.cancel()
        await asyncio.gather(request, return_exceptions=True)


def post_json(
    url: str,
    *,
    headers: dict,
    payload: dict,
    timeout: float,
    max_retries: int,
    provider: str,
    model: str,
    client: httpx.Client | None = None,
) -> dict:
    """POST JSON and return the decoded body. Raises normalized LLMError on failure."""
    if pool_call.get():
        max_retries = 0  # the pool retries on a different model
    ticket = circuits.enter(provider, model, url, headers)
    failure = None
    own_client = client is None
    try:
        deadline = pool_deadline.get()
        from app.orchestrator.cancellation import active, check
        if client is None and deadline is None and not active.get():
            client = httpx.Client(timeout=timeout)
        attempt = 0
        while True:
            check()
            try:
                deadline = pool_deadline.get()
                if deadline is not None:
                    remaining = deadline - time.monotonic()
                    if remaining < 1:
                        raise LLMTimeoutError("Free model request budget exhausted", provider=provider,
                                              model=model, details={"attempts": 0, "budget_exhausted": True})
                    # Leave time for both backups within the shared deadline.
                    timeout = min(timeout, remaining / pool_slots.get())
                reserve(provider, model, url, headers, payload,
                        charge=job_charge.get() if pool_call.get() else None)
                limits = httpx.Timeout(timeout, connect=min(10.0, timeout)) if pool_call.get() else timeout
                if client is None:
                    resp = asyncio.run(_bounded_post(url, headers, payload, timeout, deadline or time.monotonic() + timeout))
                else:
                    resp = client.post(url, headers=headers, json=payload, timeout=limits)
            except httpx.TimeoutException as exc:
                err: Exception = LLMTimeoutError(
                    f"{provider}: {type(exc).__name__} (request timeout {timeout:g}s)",
                    provider=provider, model=model, details={"error": type(exc).__name__},
                )
            except httpx.HTTPError as exc:
                err = LLMAPIError(
                    f"{provider}: network error: {type(exc).__name__}",
                    provider=provider, model=model, details={"error": str(exc)[:200]},
                )
            else:
                reset = observe(provider, resp.headers)
                if resp.status_code < 400:
                    try:
                        return resp.json()
                    except ValueError as exc:
                        err = LLMAPIError(
                            f"{provider}: invalid JSON response",
                            provider=provider, model=model, details={"error": str(exc)[:200]},
                        )
                else:
                    err = normalize_http_error(resp.status_code, resp.text, provider=provider, model=model)
                    err.details["retry_after"] = max(reset, retry_after(resp.headers.get("Retry-After")))
                    if pool_call.get() and resp.status_code in (429, 503):
                        from app.agents.llm.free import pause_model
                        delay = max(err.details["retry_after"], 60 if resp.status_code == 429 else 30)
                        if provider in {"sandbase", "cloudflare"} and resp.status_code == 429:
                            from app.agents.llm.free import window
                            window(provider, block=time.time() + delay)
                        else:
                            pause_model(provider, model, delay)
                        err.details["retry_after"] = delay
            pause = err.details.get("retry_after", 0)
            if isinstance(err, LLMModelUnavailableError) or not err.retryable or attempt >= max_retries or pause > 5:
                err.details["attempts"] = attempt + 1
                failure = err
                raise err
            delay = min(2**attempt + random.uniform(0, 0.5), 30.0)
            delay = max(delay, pause)
            if active.get():
                end = time.monotonic() + delay
                while (remaining := end - time.monotonic()) > 0:
                    time.sleep(min(remaining, 0.5))
                    check()
            else:
                time.sleep(delay)
            attempt += 1
    finally:
        circuits.finish(ticket, failure)
        if own_client and client is not None:
            client.close()


def chat_completion(
    base_url: str,
    *,
    api_key: str,
    model: str,
    system: str,
    user: str,
    temperature: float,
    max_tokens: int,
    timeout: float,
    max_retries: int,
    provider: str,
    extra_headers: dict | None = None,
    use_json_mode: bool = False,
    client: httpx.Client | None = None,
) -> tuple[str, dict]:
    """Call an OpenAI-compatible /chat/completions endpoint. Returns (text, usage)."""
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    body: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if provider == "openrouter" and model.startswith("nvidia/"):
        body["include_reasoning"] = False
        body["reasoning"] = {"max_tokens": 0}
    if use_json_mode:
        body["response_format"] = {"type": "json_object"}
    data = post_json(
        base_url.rstrip("/") + "/chat/completions",
        headers=headers, payload=body, timeout=timeout, max_retries=max_retries,
        provider=provider, model=model, client=client,
    )
    try:
        message = data["choices"][0]["message"]
        content = message.get("content") or ""
        if isinstance(content, list):  # content-part arrays
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        usage = data.get("usage", {}) or {}
        usage_info = {
            "finish_reason": data["choices"][0].get("finish_reason"),
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "tokens": usage.get("total_tokens", 0),
        }
        return str(content), usage_info
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMAPIError(
            f"{provider}: malformed chat-completion response",
            provider=provider, model=model, details={"error": str(exc)[:200]},
        ) from exc
