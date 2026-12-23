"""One offline container per untrusted workload. No host mounts or provider credentials."""
import json
from pathlib import Path
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
import uuid

from app.core.config import settings


class SandboxUnavailable(RuntimeError):
    """The container runtime could not start the validator."""


def _execute(command, data, timeout, name):
    from app.orchestrator.cancellation import active, check
    if not active.get():
        return subprocess.run(command, input=data, capture_output=True, timeout=timeout)
    check()
    end = time.monotonic() + timeout
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        with ThreadPoolExecutor(max_workers=1) as io:
            transfer = io.submit(proc.communicate, data)
            try:
                while not transfer.done():
                    check()
                    remaining = end - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    try:
                        transfer.result(timeout=min(0.5, remaining))
                    except TimeoutError:
                        continue
                stdout, stderr = transfer.result()
                check()
                return subprocess.CompletedProcess(command, proc.returncode, stdout, stderr)
            except BaseException as exc:
                if proc.poll() is None:
                    proc.kill()
                if not isinstance(exc, subprocess.TimeoutExpired):
                    # Remove only this invocation's randomly named sandbox.
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
                raise


def run_isolated(task: str, payload: dict, timeout: int) -> str:
    scripts = {"browser": "browser_check.py", "build": "application_check.py", "tests": "application_check.py",
               "application_journeys": "application_check.py"}
    script = scripts[task]
    name = "agentforge-job-" + uuid.uuid4().hex
    command = [
        "docker", "run", "--rm", "--pull=never", "--name", name, "--network", "none",
        "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
        "--pids-limit=160", "--memory=1g", "--cpus=1", "--shm-size=128m",
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=256m,mode=1777",
        "--user", "1000:1000", "-e", "HOME=/tmp", "-e", "AGENTFORGE_SANDBOX_SEED=1", "-i", "--entrypoint", "python",
        settings.sandbox_image, "-I", "/opt/agentforge/" + script, task,
    ]
    try:
        proc = _execute(command, json.dumps(payload).encode(), timeout, name)
    except FileNotFoundError as exc:
        raise SandboxUnavailable("Docker executable unavailable; restore the prototype validation runtime") from exc
    except subprocess.TimeoutExpired as exc:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20)
        raise RuntimeError(f"Isolated {task} exceeded its time limit") from exc
    if proc.returncode:
        detail = (proc.stderr or proc.stdout)[-1400:].decode(errors="replace")
        # Docker Desktop can return 1 before a container even starts.
        unavailable = detail.strip().lower().startswith((
            "permission denied while trying to connect to the docker",
            "cannot connect to the docker daemon",
            "docker: error during connect:",
            "error during connect:",
        ))
        if proc.returncode in (125, 126, 127) or unavailable:
            raise SandboxUnavailable(f"Could not start isolated {task} using {settings.sandbox_image}: {detail}")
        raise RuntimeError(f"Isolated {task} failed (exit {proc.returncode}): {detail}")
    return proc.stdout.decode()

def source_payload(root: Path, folders: tuple[str, ...]) -> dict:
    """Enumerate source directories without sending caches, prior builds or credentials."""
    import os
    files = {}
    size = 0
    for folder in folders:
        base = root / folder
        if base.is_symlink() or root.resolve() not in base.resolve().parents:
            raise ValueError("Invalid application source directory")
        for path, dirs, names in os.walk(base):
            directory = Path(path)
            dirs[:] = [d for d in dirs if d not in ("node_modules", "dist", "data", "__pycache__")
                       and not d.startswith(".") and not (directory / d).is_symlink()]
            for name in names:
                file = directory / name
                if file.is_symlink() or name.startswith(".") or file.suffix not in {
                    ".html", ".tsx", ".ts", ".jsx", ".js", ".json", ".css", ".py", ".svg"
                }:
                    continue
                size += file.stat().st_size
                if size > 10_000_000:
                    raise ValueError("Application source exceeds the 10 MB sandbox input limit")
                files[file.relative_to(root).as_posix()] = file.read_text(encoding="utf-8")
    return {"files": files}

def verify_application_journeys(root: Path, journeys: list[dict]) -> str:
    import base64

    payload = source_payload(root, ("backend",))
    dist = root / "frontend" / "dist"
    assets = {}
    size = 0
    for file in dist.rglob("*"):
        if file.is_file():
            if file.is_symlink() or dist.resolve() not in file.resolve().parents:
                raise ValueError("Invalid compiled asset")
            size += file.stat().st_size
            if size > 16_000_000:
                raise ValueError("Compiled assets exceed integration check input limit")
            assets[file.relative_to(dist).as_posix()] = base64.b64encode(file.read_bytes()).decode()
    if "index.html" not in assets:
        raise ValueError("Missing compiled application")
    payload.update(assets=assets, journeys=journeys)
    def verify():
        report = run_isolated("application_journeys", payload, timeout=180)
        if "Account and session checks passed" not in report.splitlines():
            raise SandboxUnavailable("Missing account checks. Rebuild the AgentForge sandbox image version 5.")
        return report

    try:
        return verify()
    except SandboxUnavailable:
        raise
    except RuntimeError as exc:
        # Slow browser startup and locator deadlines deserve one clean replay.
        # Never retry a failed value assertion or change code on runtime outages.
        text = str(exc)
        if "AssertionError" in text or not any(marker in text for marker in
                ("TimeoutError", "Timeout ", "API did not become ready", "exceeded its time limit")):
            raise
        report = verify()
        return "Initial browser deadline exceeded. Passed on a fresh isolated replay.\n" + report
