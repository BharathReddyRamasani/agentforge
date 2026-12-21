FROM oven/bun:1.4.5-slim@sha256:b780593f3e10918cbdaec3d5a08d52224b9198069a65eb47812085c2ec007643
WORKDIR /opt/worker
COPY package.json bun.lock ./
RUN bun install --ignore-scripts --frozen-lockfile
COPY worker.ts ./
ENV HOME=/tmp/home OPENCODE_DISABLE_MODELS_FETCH=1 OPENCODE_DISABLE_AUTOUPDATE=1 \
    OPENCODE_DISABLE_DEFAULT_PLUGINS=1 OPENCODE_DISABLE_EXTERNAL_PLUGINS=1
USER 1000:1000
ENTRYPOINT ["bun", "run", "--no-install", "/opt/worker/worker.ts"]
