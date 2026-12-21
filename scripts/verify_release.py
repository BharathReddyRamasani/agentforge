"""Run only the production boot and auth checks in a disposable Compose project."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import uuid

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    project = "afsmoke" + uuid.uuid4().hex[:12]
    cloud = os.getenv("VERIFY_GATEWAY") == "1"
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "smoke.env"
        config.write_text("SECRET_KEY=" + secrets.token_hex(32) + "\nLLM_FREE_ONLY=true\n"
                          "OPENROUTER_API_KEY=unused-offline-placeholder\nLLM_PRIMARY_PROVIDER=openrouter\n"
                          "POSTGRES_PASSWORD=" + secrets.token_hex(24) + "\nREDIS_PASSWORD=" + secrets.token_hex(24) + "\n")
        env = dict(os.environ, AGENTFORGE_ENV_FILE=config.as_posix(),
                   FRONTEND_PORT="127.0.0.1:", BACKEND_PORT="127.0.0.1:",
                   NEXT_PUBLIC_API_URL="http://localhost:8000")
        for key in ("POSTGRES_PASSWORD", "REDIS_PASSWORD", "POSTGRES_USER", "POSTGRES_DB"):
            env.pop(key, None)
        compose = ["docker", "compose", "--env-file", str(config), "-f", "docker-compose.prod.yml", "-p", project]

        if cloud:
            env.update(GATEWAY_PREFIX="http://", WEB_HOST="web.localhost", API_HOST="api.localhost",
                       GATEWAY_HTTP="127.0.0.1:", GATEWAY_HTTPS="127.0.0.1:")
            compose.extend(["-f", "docker-compose.cloud.yml"])

        def port(service, number):
            out = subprocess.check_output(compose + ["port", service, number], cwd=root, env=env, text=True)
            return "http://" + out.strip()

        try:
            subprocess.run(compose + ["up", "--build", "-d", "--wait", "--wait-timeout", "150"],
                           cwd=root, env=env, check=True, timeout=600)
            if cloud:
                api = ui = port("gateway", "80")
            else:
                api, ui = port("backend", "8000"), port("frontend", "3000")
            with httpx.Client(timeout=12, trust_env=False) as client:
                if cloud:
                    client.headers["Host"] = "web.localhost"
                assert "AgentForge" in client.get(ui + "/").raise_for_status().text
                if cloud:
                    client.headers["Host"] = "api.localhost"
                assert client.get(api + "/ready").raise_for_status().json()["ready"]
                user = {"name": "Probe", "email": "smoke@example.org", "password": secrets.token_hex(18)}
                token = client.post(api + "/api/auth/register", json=user).raise_for_status().json()["access_token"]
                headers = {"Authorization": "Bearer " + token}
                client.get(api + "/api/projects", headers=headers).raise_for_status()
                client.post(api + "/api/auth/logout", headers=headers).raise_for_status()
                assert client.get(api + "/api/projects", headers=headers).status_code == 401
            print("Production Compose boot, web, migrations, Redis, registration, authenticated access and revocation passed.")
        except Exception:
            subprocess.run(compose + ["logs", "--tail", "32", "backend", "worker", "frontend"], cwd=root, env=env)
            raise
        finally:
            subprocess.run(compose + ["down", "--volumes", "--rmi", "local"], cwd=root, env=env, check=True)


if __name__ == "__main__":
    main()