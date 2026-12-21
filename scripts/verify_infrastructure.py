"""Exercise migrations, Redis and external job dispatch on fresh loopback-only containers."""

import os
import secrets
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import ExitStack
from pathlib import Path


def main():
    password = secrets.token_hex(24)
    env = dict(os.environ, POSTGRES_PASSWORD=password)
    with ExitStack() as stack:
        scratch = Path(stack.enter_context(tempfile.TemporaryDirectory()))

        def service(image, port, *options):
            name = "agentforge-check-" + uuid.uuid4().hex
            subprocess.run(["docker", "run", "--rm", "-d", "--name", name,
                            "-p", f"127.0.0.1::{port}", *options, image],
                           check=True, stdout=subprocess.DEVNULL, env=env)
            stack.callback(subprocess.run, ["docker", "stop", name], stdout=subprocess.DEVNULL)
            binding = subprocess.check_output(["docker", "port", name, str(port)], text=True)
            return name, binding.strip().rsplit(":", 1)[1]

        pg, pg_port = service("postgres:16-alpine", 5432, "-e", "POSTGRES_PASSWORD")
        _, redis_port = service("redis:7-alpine", 6379)
        for _ in range(60):
            if subprocess.run(["docker", "exec", pg, "pg_isready", "-h", "127.0.0.1"],
                              stdout=subprocess.DEVNULL).returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Disposable PostgreSQL server failed to start")
        env.update(DATABASE_URL=f"postgresql+psycopg://postgres:{password}@127.0.0.1:{pg_port}/postgres",
                   REDIS_URL=f"redis://127.0.0.1:{redis_port}", REDIS_PASSWORD="",
                   APP_ENV="test", WORKER_MODE="external", LLM_PRIMARY_PROVIDER="mock",
                   LLM_FREE_ONLY="false", LLM_PROVIDER="mock", OPENCODE_ENABLED="false",
                   LLM_FALLBACK_PROVIDER="", WORKSPACE_DIR=str(scratch / "work"),
                   RAG_DIR=str(scratch / "rag"), SECRET_KEY=secrets.token_hex(32))
        if "--live" in sys.argv:
            env["LLM_PRIMARY_PROVIDER"] = "openrouter"
            env["LLM_FREE_ONLY"] = "true"
            env.pop("LLM_FALLBACK_PROVIDER", None)
            env["LLM_MAX_RETRIES"] = "1"
            env["MAX_AGENT_RETRIES"] = "2"
        env["VERIFY_EXPORT"] = "1" if "--export" in sys.argv else ""
        env["VERIFY_LIFECYCLE"] = "1" if "--lifecycle" in sys.argv or env["VERIFY_EXPORT"] else ""
        subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--probe"],
                       env=env, check=True)


def check_export(archive):
    """Boot the downloaded application with its packaged Compose configuration."""
    import httpx
    import zipfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        with zipfile.ZipFile(archive) as bundle:
            for name in bundle.namelist():
                if root not in (root / name).resolve().parents:
                    raise ValueError("Invalid archive member path")
            bundle.extractall(root)
        name = "afexport" + uuid.uuid4().hex[:12]
        compose = ["docker", "compose", "-p", name, "-f", str(root / "application/deployment/docker-compose.yml")]
        env = dict(os.environ, JWT_SECRET=secrets.token_hex(32), POSTGRES_PASSWORD=secrets.token_hex(24))
        with ExitStack() as cleanup:
            cleanup.callback(subprocess.run, compose + ["down", "--volumes", "--rmi", "local", "--remove-orphans"],
                             env=env, check=True)
            subprocess.run(compose + ["build", "app"], env=env, check=True)
            container = name + "-api"
            subprocess.run(compose + ["run", "-d", "--name", container, "--publish", "127.0.0.1::8001", "app"],
                           env=env, check=True)
            cleanup.callback(subprocess.run, ["docker", "rm", "-f", container], check=True)
            binding = subprocess.check_output(["docker", "port", container, "8001"], text=True).strip()
            base = "http://127.0.0.1:" + binding.rsplit(":", 1)[1]
            with httpx.Client(base_url=base, timeout=3) as client:
                for _ in range(60):
                    try:
                        if client.get("/health").is_success:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError("Exported API did not become ready")
                assert "root" in client.get("/").raise_for_status().text
                import re
                from urllib.parse import urljoin
                deep_link = "/e/book"
                index = client.get(deep_link).raise_for_status().text
                assets = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', index)
                assert assets
                for asset in assets:
                    response = client.get(urljoin(deep_link, asset)).raise_for_status()
                    assert "text/html" not in response.headers["content-type"]
                assert client.post("/api/auth/login", json={"email": "demo@example.com", "password": "DemoPass123!"}).status_code == 401
                user = {"email": "export@example.org", "password": secrets.token_hex(12)}
                client.post("/api/auth/register", json={**user, "name": "Export check"}).raise_for_status()
                token = client.post("/api/auth/login", json=user).raise_for_status().json()["access_token"]
                assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).json()["email"] == user["email"]
        print("Verified exported Compose app startup, PostgreSQL-backed authentication and built frontend", flush=True)


def probe():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from fastapi.testclient import TestClient
    from app.main import app
    from app.workers.worker import run_worker_loop
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        signup = client.post("/api/auth/register", json={"name": "Probe", "email": "probe@example.org",
                                                         "password": secrets.token_hex(12)})
        signup.raise_for_status()
        headers = {"Authorization": "Bearer " + signup.json()["access_token"]}
        project = client.post("/api/projects", headers=headers, json={"name": "Infrastructure probe"})
        project.raise_for_status()
        base = "/api/projects/" + str(project.json()["id"])
        client.post(base + "/requirements", headers=headers,
                    json={"description": "Track incoming books for a small library."}).raise_for_status()
        client.post(base + "/analyze", headers=headers).raise_for_status()
        run_worker_loop(once=True)
        workflow = client.get(base + "/workflow", headers=headers).json()
        if workflow["status"] == "FAILED":
            raise RuntimeError(workflow["last_error"])
        client.get(base + "/analysis", headers=headers).raise_for_status()
        assert client.get(base + "/workflow", headers=headers).json()["active_job"] is None
        client.post(base + "/planning", headers=headers).raise_for_status()
        run_worker_loop(once=True)
        response = client.get(base + "/plan", headers=headers)
        response.raise_for_status()
        plan = response.json()["plan"]
        assert plan["prototype_scope"]["acceptance_criteria"]
        assert plan["full_application_plan"]["phases"]
        print("Verified migrations, readiness, auth, dispatch, persisted analysis and both plans with", os.environ["LLM_PRIMARY_PROVIDER"])
        if os.environ["VERIFY_LIFECYCLE"]:
            def execute(route, data=None):
                print("Verifying", route, flush=True)
                client.post(base + route, headers=headers, json=data).raise_for_status()
                run_worker_loop(once=True)
                status = client.get(base + "/workflow", headers=headers).json()
                if status["status"] == "FAILED":
                    raise RuntimeError(status["last_error"])
                print("Persisted workflow status", status["status"], flush=True)
                return status["status"]

            assert execute("/prototype/generate") == "AWAITING_REVIEW"
            assert execute("/prototype/feedback", {"prototype_version": 1, "feedback": "Add a screen for tracking returned books."}) == "AWAITING_REVIEW"
            prototype = client.get(base + "/prototype", headers=headers).json()
            assert prototype["version"] == 2 and prototype["validation"]["verdict"] == "pass"
            assert client.post(base + "/prototype/approve", headers=headers, json={"prototype_version": 1}).status_code == 409
            client.post(base + "/prototype/approve", headers=headers, json={"prototype_version": 2}).raise_for_status()
            assert execute("/engineering/start") == "COMPLETED"
            archive = client.get(base + "/download?type=application", headers=headers)
            archive.raise_for_status()
            import io
            import zipfile
            with zipfile.ZipFile(io.BytesIO(archive.content)) as bundle:
                assert bundle.testzip() is None
                assert "application/frontend/dist/index.html" in bundle.namelist()
            if os.environ.get("AGENTFORGE_REHEARSAL_OUTPUT") and os.environ["LLM_PRIMARY_PROVIDER"] == "mock":
                import hashlib
                import json

                directory = Path(os.environ["AGENTFORGE_REHEARSAL_OUTPUT"]).resolve()
                directory.mkdir(parents=True, exist_ok=True)
                report = client.get(base + "/evidence", headers=headers).raise_for_status().json()
                full = client.get(base + "/download?type=full", headers=headers).raise_for_status().content
                assert hashlib.sha256(full).hexdigest() == report["latest_engineering"]["packages"]["full"]
                (directory / "Library-rehearsal.zip").write_bytes(full)
                (directory / "Library-rehearsal.json").write_text(json.dumps(report, indent=2), encoding="utf8")
            if os.environ.get("VERIFY_EXPORT"):
                check_export(io.BytesIO(archive.content))
            print("Verified prototype revision, approval, engineering, test execution and application archive")


if __name__ == "__main__":
    probe() if "--probe" in sys.argv else main()
