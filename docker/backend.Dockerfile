FROM docker:29-cli AS docker_cli
FROM node:20-bookworm-slim AS node_cli
FROM python:3.11-slim
COPY --from=node_cli /usr/local/bin/node /usr/local/bin/node
COPY --from=docker_cli /usr/local/bin/docker /usr/local/bin/docker

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && node --version && docker --version

WORKDIR /srv/agentforge/backend

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .

ENV DATABASE_URL=postgresql+psycopg://agentforge:agentforge@postgres:5432/agentforge \
    REDIS_URL=redis://redis:6379/0 \
    WORKSPACE_DIR=/srv/agentforge/workspace \
    RAG_DIR=/srv/agentforge/data/rag \
    CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
