"""Prepare a private cloud configuration without provisioning resources."""
import argparse
import getpass
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def hostname(value):
    if len(value) > 253 or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", value):
        raise argparse.ArgumentTypeError("Use a lowercase DNS hostname without scheme or port")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=hostname, default="app.example.org")
    parser.add_argument("--api", type=hostname, default="api.example.org")
    parser.add_argument("--runner", type=hostname, default="runner.example.org")
    parser.add_argument("--certs", type=Path, default=Path("/etc/agentforge/runner"))
    parser.add_argument("--initialize", action="store_true", help="Write a new root .env on the deployment host")
    args = parser.parse_args()
    hosts = [args.web, args.api, args.runner]
    if len(set(hosts)) != 3 or args.web.split(".", 1)[1] != args.api.split(".", 1)[1]:
        parser.error("Use distinct hostnames and sibling web and API subdomains")
    key = "unused-configuration-check"
    if args.initialize:
        if any(h.endswith(".example.org") for h in hosts):
            parser.error("Specify all three DNS names")
        if (ROOT / ".env").exists():
            parser.error("A private .env already exists. It has been left unchanged.")
        if not args.certs.is_absolute() or not all((args.certs / name).is_file() for name in ("ca.pem", "cert.pem", "key.pem")):
            parser.error("Provide an absolute path to the runner client certificate directory")
        key = getpass.getpass("New OpenRouter key (hidden): ").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{24,}", key):
            parser.error("Expected an OpenRouter API key")
    values = dict(WEB_HOST=args.web, API_HOST=args.api, NEXT_PUBLIC_API_URL="https://" + args.api,
                  CORS_ORIGINS="https://" + args.web, APP_ENV="production", LLM_FREE_ONLY="true",
                  FREE_NVIDIA_BUILD="false", LLM_PRIMARY_PROVIDER="openrouter", LLM_FALLBACK_PROVIDER="",
                  OPENROUTER_API_KEY=key, OPENCODE_ENABLED="false", SECRET_KEY=secrets.token_hex(48),
                  POSTGRES_PASSWORD=secrets.token_hex(32), REDIS_PASSWORD=secrets.token_hex(32),
                  SANDBOX_DOCKER_HOST="tcp://" + args.runner + ":2376", SANDBOX_CLIENT_CERTS=args.certs.as_posix())
    if not re.fullmatch(r"/[a-zA-Z0-9/_.-]+", values["SANDBOX_CLIENT_CERTS"]):
        parser.error("Expected a Linux runner client certificate directory")
    content = "".join(f"{k}={v}\n" for k, v in values.items())
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "candidate.env"
        config.write_text(content, encoding="utf8")
        env = {k: v for k, v in os.environ.items() if k not in values}
        env["AGENTFORGE_ENV_FILE"] = config.as_posix()
        subprocess.run(["docker", "compose", "--env-file", str(config), "-f", "docker-compose.prod.yml",
                        "-f", "docker-compose.cloud.yml", "-f", "docker-compose.runner.yml",
                        "config", "--quiet"], env=env, cwd=ROOT, check=True)
    if args.initialize:
        fd = os.open(ROOT / ".env", os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
        with os.fdopen(fd, "w", encoding="utf8") as f:
            f.write(content)
        print("Created private .env. No services started.")
    else:
        print("Cloud configuration parsed using disposable credentials. No resources provisioned.")


if __name__ == "__main__":
    main()
