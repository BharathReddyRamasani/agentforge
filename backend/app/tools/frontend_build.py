"""Frontend build harness: installs and builds the generated React + Vite application
in a sandboxed subprocess with timeouts. Feeds the engineering build->fix->rebuild loop."""

import base64
import json
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.tools.isolated import run_isolated, source_payload


class BuildCancelled(Exception):
    """Raised when cancellation is requested between build sub-stages."""


@dataclass
class BuildResult:
    ok: bool
    stage: str
    output: str
    dist_path: str


def _npm() -> str | None:
    resolved = shutil.which("npm") or shutil.which("npm.cmd")
    return resolved


def node_available() -> bool:
    return _npm() is not None


def build_frontend(
    app_root: str | Path,
    on_phase: Callable[[dict], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> BuildResult:
    """npm install (if needed) + vite build for the generated app frontend.

    on_phase receives {"phase": "npm_install"|"vite_build", "event": "started"|"finished",
    "ok": bool, "duration_s": float} so orchestrators can stream sub-stage progress.
    should_cancel is polled between sub-stages; on True, BuildCancelled is raised.
    """
    root = Path(app_root)
    dist = root / "frontend" / "dist"
    if should_cancel and should_cancel():
        raise BuildCancelled("Build cancelled")
    if on_phase:
        on_phase({"phase": "vite_build", "event": "started"})
    import time
    start = time.monotonic()
    try:
        files = json.loads(run_isolated("build", source_payload(root, ("frontend",)), settings.sandbox_timeout))
        if "index.html" not in files:
            raise ValueError("No index.html in build output")
        with tempfile.TemporaryDirectory(dir=dist.parent) as temp:
            staging = Path(temp) / "new"
            staging.mkdir()
            for name, content in files.items():
                file = (staging / name).resolve()
                if staging.resolve() not in file.parents:
                    raise ValueError("Invalid bundle path")
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(base64.b64decode(content, validate=True))
            previous = Path(temp) / "previous"
            if dist.exists():
                dist.rename(previous)
            try:
                staging.rename(dist)
            except OSError:
                if previous.exists():
                    previous.rename(dist)
                raise
        result = BuildResult(True, "frontend_build", "TypeScript and Vite exited successfully", str(dist))
    except (ValueError, RuntimeError, OSError) as exc:
        result = BuildResult(False, "frontend_build", str(exc), "")
    if on_phase:
        on_phase({"phase": "vite_build", "event": "finished", "ok": result.ok,
                  "duration_s": round(time.monotonic() - start, 2)})
    return result
