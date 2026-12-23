# AgentForge — Deployment

## Environments

| Mode | DB | Queue | Worker | Secrets |
|---|---|---|---|---|
| Local dev | SQLite (`./data/agentforge.db`) | in-process fallback | in-process thread | dev defaults |
| `docker compose up --build` | PostgreSQL 16 | Redis 7 | external `worker` service | `.env` |
| `docker-compose.prod.yml` | PostgreSQL 16 | Redis 7 | `worker` service only | `.env` (prod values) |

## Production start

```bash
# Populate a private .env from .env.example on the deployment host.
docker compose -f docker-compose.prod.yml -f docker-compose.runner.yml config --quiet
docker compose -f docker-compose.prod.yml -f docker-compose.runner.yml up --build -d --wait
curl http://localhost:8000/ready
```

Set fresh, URL-safe POSTGRES_PASSWORD and REDIS_PASSWORD, an independent randomly generated SECRET_KEY, LLM_FREE_ONLY=true and a valid OPENROUTER_API_KEY. Production excludes the development-only NVIDIA Build routes. Set NEXT_PUBLIC_API_URL to the public HTTPS API origin and CORS_ORIGINS to the exact HTTPS web origin. Rebuild the frontend if that origin changes. The backend and worker share persistent volumes.

Build agentforge-runtime:5 from docker/sandbox on the dedicated execution daemon. If OpenCode is enabled, also build agentforge-opencode:2.5.1 from docker/opencode. Set SANDBOX_DOCKER_HOST and SANDBOX_CLIENT_CERTS for mutual TLS. The base Compose file alone supports sign-in and storage checks, but cannot run isolated jobs without a reachable runner. Never expose a Docker control port publicly.

The five application services are frontend, backend, worker, PostgreSQL and Redis. Restrict direct access to the internal ports. Route web traffic to port 3000 and API traffic to port 8000. Forward the original Host and HTTPS protocol, permit WebSocket upgrades at /api/projects/{id}/application/session and disable buffering on event streams. Restrict trusted proxy IPs to the reverse proxy. Exclude URL query strings from proxy and application access logs because links can include bearer tokens. Test the external origin before opening registration.

## How production differs from dev

- `APP_ENV=production` → demo account seeding disabled.
- No reload/debug flags anywhere (uvicorn runs without `--reload` in all images).
- API startup applies Alembic migrations before the worker becomes eligible to start.
- `restart: unless-stopped`, service healthchecks, `postgres`/`redis`/`backend` ordering via
  `depends_on: condition`.
- Persistent volumes: `pgdata`, `redisdata`, `workspace` (generated apps + ZIPs), `ragdata`.
- Resource limits on the worker (compose `deploy.resources.limits`).

## Reverse proxy (recommended)

Terminate TLS in front of `:8000` (nginx/Caddy/Traefik), forward `/` to the backend, set
`CORS_ORIGINS` to the exact frontend origin, and keep `/docs` disabled or firewalled
(`--no-docs` can be added by setting FastAPI `docs_url=None` via env in future; today,
restrict at the proxy).

## Operations

- Health: `GET /health` (liveness) · `GET /ready` (checks DB + queue).
- Logs: structured JSON on stdout (`request_id`, `project_id`, `agent`, `event`, …);
  collect with any log shipper. Secrets are redacted by the formatter.
- Scaling: run more `worker` replicas (jobs are queue-distributed); the API is stateless
  except for local sqlite dev mode (use Postgres when scaling).
