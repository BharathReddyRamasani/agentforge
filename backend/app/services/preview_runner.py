"""Executed only inside the offline preview container, never imported by the API."""
import base64
import json
import os
from pathlib import Path
import secrets
import sys


def main():
    wire = sys.stdout
    sys.stdout = sys.stderr
    root = Path("/tmp/preview")
    root.mkdir()
    for name, content in json.loads(sys.stdin.readline())["files"].items():
        target = (root / name).resolve()
        if root not in target.parents or not name.startswith("backend/"):
            raise ValueError("Invalid application path")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf8")
    os.chdir(root / "backend")
    os.environ.update(AGENTFORGE_SANDBOX_SEED="1", JWT_SECRET=secrets.token_hex(32), DATABASE_URL="sqlite:////tmp/preview.db")
    sys.path.insert(0, os.getcwd())
    from fastapi.testclient import TestClient
    from main import app

    with TestClient(app, raise_server_exceptions=False, follow_redirects=False) as client:
        print('{"ready":true}', file=wire, flush=True)
        for line in sys.stdin:
            request = json.loads(line)
            response = client.request(request["method"], request["path"],
                                      headers=request["headers"], content=base64.b64decode(request["body"]))
            print(json.dumps({"status": response.status_code,
                              "type": response.headers.get("content-type", "application/octet-stream"),
                              "body": base64.b64encode(response.content).decode("ascii")}), file=wire, flush=True)


if __name__ == "__main__":
    main()
