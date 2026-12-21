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
ACTIVE = set()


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


async def session(socket: WebSocket, root: Path, owner: int):
    """No host mounts, exposed ports or platform credentials."""
    key = (owner, uuid.uuid4().hex)
    if len(ACTIVE) >= 4 or sum(uid == owner for uid, _ in ACTIVE) >= 2:
        await socket.close(code=1008)
        return
    ACTIVE.add(key)
    name = "agentforge-preview-" + key[1]
    proc = None
    try:
        await socket.accept()
        payload = await asyncio.to_thread(source_payload, root, ("backend",))
        runner = (HERE / "preview_runner.py").read_text(encoding="utf8")
        proc = await asyncio.create_subprocess_exec(
            "docker", "run", "--rm", "--pull=never", "--name", name, "--network", "none",
            "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--pids-limit=64", "--memory=512m", "--cpus=1", "--user", "1000:1000",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=96m,mode=1777", "-e", "HOME=/tmp",
            "-i", "--entrypoint", "timeout", settings.sandbox_image,
            "910", "python", "-I", "-u", "-c", runner,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=4_000_000,
        )

        async def exchange(message):
            proc.stdin.write(json.dumps(message).encode() + b"\n")
            await proc.stdin.drain()
            return json.loads(await proc.stdout.readline())

        if await asyncio.wait_for(exchange(payload), 30) != {"ready": True}:
            raise ValueError("Preview startup failed")
        await socket.send_json({"ready": True})
        async with asyncio.timeout(900):
            for _ in range(1000):
                raw = await socket.receive_text()
                if len(raw) > 2_100_000:
                    raise ValueError("Preview request too large")
                data = json.loads(raw)
                result = await asyncio.wait_for(exchange(normalize_request(data)), 25)
                await socket.send_json({"id": data["id"], "status": result["status"],
                                        "type": result["type"], "body": result["body"]})
        await socket.close()
    except WebSocketDisconnect:
        pass
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, TimeoutError):
        if socket.client_state.name == "CONNECTED":
            await socket.close(code=1011)
    finally:
        ACTIVE.discard(key)
        if proc and proc.returncode is None:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 3)
            except asyncio.TimeoutError:
                cleanup = await asyncio.create_subprocess_exec(
                    "docker", "rm", "-f", name, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                await asyncio.wait_for(cleanup.wait(), 15)
