"""Local-only presentation launcher. No package installation or cloud changes."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from contextlib import ExitStack
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "frontend"
BACKEND = ROOT / "backend"


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def wait_ready(proc, url):
    for _ in range(100):
        if proc.poll() is not None:
            raise SystemExit(f"Service exited before {url} was ready. Check the service output.")
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.4)
    raise SystemExit(f"Timed out waiting for {url}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["live", "local", "rehearsal"], required=True)
    parser.add_argument("--check", action="store_true", help="Check prerequisites and exit")
    parser.add_argument("--smoke", action="store_true", help="Start both services, verify readiness, then stop")
    parser.add_argument("--build", action="store_true", help="Build the local frontend before starting")
    options = parser.parse_args()
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or newer required")
    node = shutil.which("node")
    if not node or not shutil.which("docker") or not (WEB / "node_modules/next/dist/bin/next").is_file():
        raise SystemExit("Install Node, Docker and frontend dependencies first.")
    for port in (8000, 3000):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is in use. Existing services were left untouched.")
    live = options.mode == "live"
    folder = ROOT / "tmp" / "conference" / options.mode
    folder.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith("LLM_PROVIDER_")}
    env.update(APP_ENV="development" if live else "test", WORKER_MODE="thread",
               WORKSPACE_DIR=str(folder / "work"), RAG_DIR=str(folder / "rag"),
               DATABASE_URL="sqlite:///" + (folder / "projects.db").as_posix(),
               REDIS_URL="fakeredis://", CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000",
               SECRET_KEY=secrets.token_hex(32), SEED_DEMO_USER="false",
               LLM_FREE_ONLY="true" if live else "false", LLM_FALLBACK_PROVIDER="",
               LLM_PROVIDER="openrouter" if live else "mock",
               LLM_PRIMARY_PROVIDER="openrouter" if live else "mock")
    env["LLM_LOCAL_ONLY"] = "true" if options.mode == "local" else "false"
    if not live:
        env.update(OPENCODE_ENABLED="false", OPENROUTER_API_KEY="", NVIDIA_API_KEY="",
                   GEMINI_API_KEY="", GROQ_API_KEY="", SANDBASE_API_KEY="", OPENCODE_ZEN_API_KEY="", LLM_API_KEY="")
    if options.mode == "local":
        env.update(LLM_PROVIDER="openrouter", LLM_PRIMARY_PROVIDER="openrouter", EMBEDDING_PROVIDER="tfidf")
    check = """from app.main import app
from app.core.config import settings
from app.agents.llm.factory import get_llm_provider
import subprocess
print("Provider mode:", "local" if settings.llm_local_only else get_llm_provider("Planning Agent").name)
subprocess.run(["docker","image","inspect",settings.sandbox_image], stdout=subprocess.DEVNULL,check=True,timeout=25)
"""
    subprocess.run([sys.executable, "-c", check], cwd=BACKEND, env=env, check=True)
    web_env = dict(os.environ, NEXT_PUBLIC_API_URL="http://localhost:8000", NEXT_TELEMETRY_DISABLED="1")
    command = [node, "node_modules/next/dist/bin/next"]
    if options.build:
        subprocess.run(command + ["build"], cwd=WEB, env=web_env, check=True)
    if not (WEB / ".next/BUILD_ID").exists() or not any(
        b"http://localhost:8000" in f.read_bytes() for f in (WEB / ".next/static").rglob("*.js")
    ):
        raise SystemExit("The local conference build is missing. Repeat with --build.")
    if options.check:
        print("Local prerequisites verified. No inference requested.")
        return
    print({"live": "LIVE - free model inference", "local": "LOCAL - no model inference",
               "rehearsal": "REHEARSAL - simulated model responses"}[options.mode], flush=True)
    with ExitStack() as stack:
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                                "--port", "8000", "--no-access-log"], cwd=BACKEND, env=env)
        stack.callback(stop, api)
        wait_ready(api, "http://localhost:8000/ready")
        web = subprocess.Popen(command + ["start", "-H", "127.0.0.1", "-p", "3000"], cwd=WEB, env=web_env)
        stack.callback(stop, web)
        wait_ready(web, "http://127.0.0.1:3000/")
        if options.smoke:
            print("Ready. Stopping temporary conference services.")
            return
        print("Open http://localhost:3000/ - Ctrl+C stops both services", flush=True)
        while web.poll() is None and api.poll() is None:
            time.sleep(1)
        raise SystemExit("A presentation service exited. The other service has been stopped.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass