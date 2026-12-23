"""A short-lived offline backend per authenticated application preview."""
import asyncio
import base64
import json
from pathlib import Path
import re
import uuid

from fastapi import WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.tools.isolated import source_payload

HERE = Path(__file__).parent
ACTIVE = {}
GRACE = 15 * 60
LIFETIME = 2 * 60 * 60


def preview_page(dist: Path) -> str:
    """Only the trusted host runs at the API origin. Vite runs in an opaque frame."""
    if dist.is_symlink() or (dist / "index.html").is_symlink():
        raise ValueError("Invalid preview path")
    index = (dist / "index.html").read_text(encoding="utf8")
    scripts, styles = [], []
    size = 0
    pattern = r"""(?:src|href)=["'](?:\./|/)?(assets/[a-zA-Z0-9._-]+\.(?:css|js))["']"""
    for name in re.findall(pattern, index):
        path = (dist / name).resolve()
        if dist.resolve() not in path.parents or not path.is_file():
            raise ValueError("Missing preview asset")
        size += path.stat().st_size
        if size > 16_000_000:
            raise ValueError("Preview exceeds size limit")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        if name.endswith(".js"):
            scripts.append(f'<script type="module" src="data:text/javascript;base64,{encoded}"></script>')
        else:
            styles.append(f'<link rel="stylesheet" href="data:text/css;base64,{encoded}">')
    if not scripts:
        raise ValueError("No compiled application entry point")
    client = (HERE / "preview_client.js").read_text(encoding="utf8")
    child = (
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\' data:; '
        'style-src \'unsafe-inline\' data:; font-src data:; img-src data: blob:; base-uri \'none\'; form-action \'none\'">'
        + "".join(styles) + '<div id="root"></div><script>' + client + '</script>' + "".join(scripts)
    )
    host = (HERE / "preview_host.html").read_text(encoding="utf8")
    return host.replace("/*DOCUMENT*/", json.dumps(child).replace("<", "\\u003c"))


def normalize_request(data):
    if not isinstance(data, dict) or type(data.get("id")) is not int:
        raise ValueError("Invalid request")
    path = data.get("path")
    if (not isinstance(path, str) or not path.startswith("/api/") or len(path) > 8192
            or any(c in path for c in ("\n", "\r", "\\", "#"))):
        raise ValueError("Invalid application route")
    if data.get("method") not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise ValueError("Invalid method")
    headers = data.get("headers", {})
    if not isinstance(headers, dict):
        raise ValueError("Invalid headers")
    headers = {k: v for k, v in headers.items() if k in ("authorization", "content-type", "accept")}
    if any(not isinstance(v, str) or len(v) > 8192 or "\n" in v or "\r" in v for v in headers.values()):
        raise ValueError("Invalid headers")
    body = data.get("body", "")
    if not isinstance(body, str) or len(body) > 2_000_000:
        raise ValueError("Invalid body")
    base64.b64decode(body, validate=True)
    return dict(method=data["method"], path=path, headers=headers, body=body)


class Runtime:
    """One serialized, isolated app per signed-in browser session and build."""

    def __init__(self, key):
        self.key = key
        self.name = "agentforge-preview-" + uuid.uuid4().hex
        self.proc = self.timer = None
        self.lock = asyncio.Lock()
        self.clients = 0
        self.deadline = asyncio.get_running_loop().time() + LIFETIME
        self.app_token = ""
        self.remaining = 10000
        self.closed = False
        self.started = False

    async def start(self, root):
        payload = await asyncio.to_thread(source_payload, root, ("backend",))
        runner = (HERE / "preview_runner.py").read_text(encoding="utf8")
        self.proc = await asyncio.create_subprocess_exec(
            "docker", "run", "--rm", "--pull=never", "--name", self.name, "--network", "none",
            "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--pids-limit=64", "--memory=512m", "--cpus=1", "--user", "1000:1000",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=96m,mode=1777", "-e", "HOME=/tmp",
            "-i", "--entrypoint", "timeout", settings.sandbox_image,
            str(LIFETIME + 45), "python", "-I", "-u", "-c", runner,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=4_000_000,
        )

        if await asyncio.wait_for(self.exchange(payload), 40) != {"ready": True}:
            raise ValueError("Preview startup failed")
        self.started = True

    async def exchange(self, message):
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        await self.proc.stdin.drain()
        return json.loads(await self.proc.stdout.readline())

    async def stop(self):
        if self.closed:
            return
        self.closed = True
        if ACTIVE.get(self.key) is self:
            ACTIVE.pop(self.key)
        if self.timer:
            self.timer.cancel()
        self.app_token = ""
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.close()
            try:
                await asyncio.wait_for(self.proc.wait(), 3)
            except asyncio.TimeoutError:
                cleanup = await asyncio.create_subprocess_exec(
                    "docker", "rm", "-f", self.name, stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL)
                await asyncio.wait_for(cleanup.wait(), 15)

    def detach(self):
        self.clients -= 1
        if not self.clients and not self.closed:
            loop = asyncio.get_running_loop()
            def expire():
                if not self.clients:
                    ACTIVE.pop(self.key, None)
                    asyncio.create_task(self.stop())
            self.timer = loop.call_at(min(self.deadline, loop.time() + GRACE), expire)


async def shutdown_previews():
    await asyncio.gather(*(r.stop() for r in list(ACTIVE.values())), return_exceptions=True)


async def session(socket: WebSocket, root: Path, owner: int, identity: str, authorize):
    """Identity is a one-way login fingerprint. Platform credentials never enter Docker."""
    try:
        build = (root / "frontend/dist/index.html").stat().st_mtime_ns
    except OSError:
        await socket.close(code=1011)
        return
    key = (owner, identity, root.resolve(), build)
    await socket.accept()
    runtime = ACTIVE.get(key)
    if not runtime:
        if len(ACTIVE) >= 4 or sum(k[0] == owner for k in ACTIVE) >= 2:
            idle = [r for k, r in ACTIVE.items() if k[0] == owner and not r.clients]
            if not idle:
                await socket.close(code=4429)
                return
            asyncio.create_task(idle[0].stop())
            ACTIVE.pop(idle[0].key)
        runtime = ACTIVE[key] = Runtime(key)
    if runtime.clients >= 6:
        await socket.close(code=4429)
        return
    if runtime.timer:
        runtime.timer.cancel()
    runtime.clients += 1
    try:
        async with runtime.lock:
            if not runtime.proc and not runtime.closed:
                try:
                    await runtime.start(root)
                except (Exception, asyncio.CancelledError):
                    await runtime.stop()
                    raise
        if runtime.closed:
            await socket.close(code=1011)
            return
        if not await authorize():
            await socket.close(code=4401)
            return
        await socket.send_json({"ready": True, "runtime": runtime.name, "appToken": runtime.app_token,
                                "seconds": int(runtime.deadline - asyncio.get_running_loop().time())})
        async with asyncio.timeout_at(runtime.deadline):
            while not runtime.closed:
                try:
                    raw = await asyncio.wait_for(socket.receive_text(), 60)
                except asyncio.TimeoutError:
                    raw = '{"ping":true}'
                if not await authorize():
                    await socket.close(code=4401)
                    return
                if len(raw) > 2_100_000:
                    raise ValueError("Preview request too large")
                data = json.loads(raw)
                if data == {"ping": True}:
                    await socket.send_json({"alive": True})
                    continue
                if isinstance(data, dict) and set(data) == {"logout"}:
                    if data["logout"] == runtime.app_token:
                        runtime.app_token = ""
                    continue
                request = normalize_request(data)
                async with runtime.lock:
                    if runtime.closed or runtime.remaining <= 0:
                        break
                    runtime.remaining -= 1
                    try:
                        result = await asyncio.wait_for(runtime.exchange(request), 25)
                    except (Exception, asyncio.CancelledError):
                        await runtime.stop()
                        raise
                    if request["path"] == "/api/auth/login" and 200 <= result["status"] < 300:
                        try:
                            token = json.loads(base64.b64decode(result["body"])).get("access_token")
                            if isinstance(token, str) and token.isascii() and len(token) <= 8192:
                                runtime.app_token = token
                        except (ValueError, AttributeError):
                            pass
                    if result["status"] == 401 and request["headers"].get("authorization") == "Bearer " + runtime.app_token:
                        runtime.app_token = ""
                await socket.send_json({"id": data["id"], "status": result["status"],
                                        "type": result["type"], "body": result["body"]})
        await runtime.stop()
        await socket.close(code=4408)
    except WebSocketDisconnect:
        pass
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, TimeoutError):
        if not runtime.proc or runtime.proc.returncode is not None or runtime.deadline <= asyncio.get_running_loop().time():
            await runtime.stop()
        if socket.client_state.name == "CONNECTED":
            code = 4408 if runtime.started and runtime.deadline <= asyncio.get_running_loop().time() else 1011
            await socket.close(code=code)
    finally:
        runtime.detach()
