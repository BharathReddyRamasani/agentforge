# AgentForge cloud handoff

This package provisions nothing. It targets a Linux host with Docker Compose supporting !reset, persistent storage and a separate isolated Docker execution daemon. The local rehearsal is suitable for a conference without a public host. Hosting, domains and traffic may incur charges if provisioned later.

## Before deployment

- Prepare two sibling DNS records for the web application and API pointing to the gateway. Use a private DNS name for the runner. Allow inbound web traffic only on TCP 80 and 443. Restrict administrative access. Check that 172.29.243.0/28 does not conflict with existing networks.
- Treat the runner as disposable and isolated from production networks and data. Require mutual TLS on the private daemon. Allow access only from the application host. Place its client ca.pem, cert.pem and key.pem in a private directory outside the project. Do not mount the host Docker socket.
- Build `docker build -t agentforge-runtime:5 docker/sandbox` on the runner. The initial configuration uses free-only routing and Auto with native engineering. To enable SDK execution, follow [OpenCode](OPENCODE.md) and build the matching runner image first.
- Rotate previously exposed API keys and use a fresh OpenRouter credential. No key or production database is included. Neither the public DNS names nor the external TLS chain have been tested.

## Configure on a fresh application host

Extract AgentForge-source.zip and enter its repository root. Run the first command alone to validate the Compose configuration with disposable values. The second command creates a private .env and prompts for a key without echoing it. Replace all sample names first. Keep a secure backup of the environment. Never print the resolved Compose config in CI logs.

```bash
python3 scripts/prepare_cloud.py
python3 scripts/prepare_cloud.py --initialize --web app.yourdomain.org --api api.yourdomain.org --runner runner.internal.net --certs /etc/agentforge/runner
docker compose -f docker-compose.prod.yml -f docker-compose.cloud.yml -f docker-compose.runner.yml config --quiet
docker compose -f docker-compose.prod.yml -f docker-compose.cloud.yml -f docker-compose.runner.yml up -d --build --wait
curl --fail https://api.yourdomain.org/ready
```

Caddy terminates HTTPS and proxies the two hosts. Only gateway ports are published. Keep GATEWAY_PREFIX unset in production. The API trusts forwarded headers from the gateway address. Leave query strings out of access logs. Redeploy the web build after any API hostname change.

## Go-live gates

Keep access restricted to conference reviewers until abuse protection, rate limits, backups and restore have been tested. Verify both origins in a browser, event updates, two-account isolation, a new live generation, approval, sandboxed app login, WebSocket preview, evidence hash and exported application behavior. The readiness endpoint checks database and queue only.

Before upgrading, stop new jobs, drain the worker, take a consistent PostgreSQL backup and snapshot the workspace, retrieval data, Redis state and gateway volumes. Retain the previous source and image digests. For rollback, stop writers, restore matching database and volume snapshots into a separate stack, start the previous images, repeat the gates and switch traffic only after verification. Never remove production volumes as part of an upgrade.

For a disposable local HTTP gateway test run `VERIFY_GATEWAY=1 python scripts/verify_release.py` on Linux. This exercises both virtual hosts with temporary credentials. It skips certificate issuance and remote execution.
