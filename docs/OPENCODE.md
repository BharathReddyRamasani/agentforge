# OpenCode execution in AgentForge

**Decision, 15 December 2026.** Enable the embedded TypeScript SDK as an opt-in source editor for the Backend, Frontend and Debugging agents. Its value is the ability to read the actual project files, make changes and respond to tool feedback within a single assignment. The native editor depends on one-shot before/after snippets and matching heuristics. Neither approach guarantees a working app. Retain the native path by default while measuring time, spend and acceptance rates on representative projects. The live canary tests one small function.

## Repository audit

The audit covered the backend Python modules, generators, migrations, tests, Docker validators, deployment configuration and Manus API contract. Findings refer to the working tree, including changes present before this integration.

| Area | What executes | Limits |
| --- | --- | --- |
| Orchestrator | `app/orchestrator/engine.py`, `state.py` and `workers/jobs.py` drive a SQLAlchemy state machine with durable jobs, project leases, PostgreSQL advisory locks and retries. Redis wakes workers and publishes events. | This checkout has no LangGraph imports, graph, dependency or checkpointer. The [earlier architecture audit](AGENTFORGE_IMPLEMENTATION_AUDIT.md) confirms the choice. The integration preserves this runner. There is no LangGraph integration to claim. |
| Inference and memory | `agents/base.py` retrieves filtered project context, validates structured outputs and records tasks. `agents/llm` resolves global and per-agent providers and an explicit fallback. `rag` stores per-project vectors in locked JSON namespaces with TF-IDF or configured embeddings. | The development mock provider uses deterministic handlers, including for review. Provider defaults and registry hints alone do not prove tool compatibility. Memory is file-backed and needs a shared durable volume. |
| Requirements through approval | Requirement Analysis and Planning produce versioned, schema-checked results. Planning also handles revisions. Product/UX & Prototype uses model-authored markup, styles, JavaScript and journeys on the live path. Browser checks, feedback, recorded owner approval and the reviewed digest gate engineering. | Mock prototypes use the deterministic renderer. Static validation and approved browser journeys cover different subsets of behavior. |
| Application production | Architecture defines contracts. Database generates SQL, seed data and ORM files. Backend and Frontend materialize FastAPI and React scaffolds plus validated edits in per-project directories. Git commits are best-effort. | Templates constrain the stack. Generating SQL does not provision a database. Native source edits can fail when a snippet is ambiguous. |
| Acceptance | Integration compares routes and entity definitions statically. Testing writes baseline and live workflow tests. Docker runs TypeScript/Vite, pytest and, when present, approved browser journeys. Debugging repairs and retries. Review/Critic and Security/Quality perform independent model review and additional static secret checks. | Regex checks, model verdicts and generated tests have limited coverage. A sandbox failure blocks acceptance. There is no general proof of application security. |
| Delivery | Documentation and Deployment write generated instructions, manifests and scripts. The runner verifies required files and packages five ZIPs. FastAPI provides authenticated downloads, previews, events and project state. | Deployment means preparation. No remote application is provisioned. The separate Manus product UI is unchanged. |

## Architecture and SDK evaluation

```mermaid
flowchart TB
  UI[Manus client] -->|REST and SSE| API[FastAPI]
  API --> DB[(PostgreSQL jobs, approvals, executions and events)]
  API --> Q[(Redis)]
  Q --> W[WorkflowRunner]
  DB <--> W
  W <--> M[Project RAG]
  W --> P[Analysis and plan]
  P --> U[Prototype and browser validation]
  U --> H{Human review}
  H -->|Feedback| P
  H -->|Recorded approval| A[Architecture and database]
  A --> B[Backend and frontend design]
  B --> E[Python assignment adapter]
  E <-->|Private JSON lines| C[Offline container with embedded OpenCode]
  E -->|Server-side HTTPS relay| L[Zen, OpenRouter or NVIDIA Build]
  E --> V[Validated edits and project artifacts]
  V --> T[Independent build, integration, tests and journeys]
  T -->|Failure within retry budget| D[Debugging Agent]
  D --> E
  T -->|Pass| R[Review and security]
  R --> F[Documentation, deployment files and downloads]
```

The diagram shows the enabled path. The controller still dispatches the 14 logical roles. When disabled, the same coding agents use native edits. The Database Agent remains responsible for its deterministic schema and ORM generation. The SDK has no database connection, shell, build tool, approval, RAG write or publication authority.

| Option | Assessment |
| --- | --- |
| A. Disposable TypeScript host | Selected. The [SDK overview](https://opencode.ai/docs/build/sdk) and [product reference](https://opencode.ai/sdk) describe the in-process router. The inspected npm release [@opencode/sdk 2.5.1](https://www.npmjs.com/package/@opencode/sdk/v/2.5.1) exposes `OpenCode.create`, `sessions.create`, `sessions.prompt`, `events.subscribe`, `sessions.interrupt` and `close`. Each host costs a cold start and its own memory. No control listener, CLI service or persistent session is needed. |
| B. Separate server | The [network client](https://opencode.ai/docs/build/client) and [server API](https://opencode.ai/docs/build/api) support remote management. A shared server adds credential, tenancy, location, transport and cleanup concerns. Per-job servers would duplicate the container lifecycle. |
| C. Earlier SDK or direct HTTP | The inspected [@opencode-ai/sdk 1.19.6](https://www.npmjs.com/package/@opencode-ai/sdk/v/1.19.6) contains a client and a helper launching `opencode serve`, including a `/v2` export. This differs from the embedded package. The installed Windows CLI was 2.3.0 and is unused. A hand-written Python HTTP client would have to track the server API and session events separately. |

The two SDK versions were the npm latest tags at inspection. The image pins Bun 1.4.5 by digest, the embedded package and a frozen lock. Overrides for tar, ws, zod, glob and minimatch address transitive advisories. Recheck overrides on upgrades. Some cross major versions, so test all enabled provider paths again after changing pins.

## Engineering modes

After approving a prototype, leave **Auto** selected and choose **Start Autonomous Engineering**.
The selector also appears on engineering retries. Each run has its own choice. Existing
clients can still POST without a body to `/api/projects/{id}/engineering/start`. An optional
JSON body such as `{"execution_mode":"standard"}` selects an override. POST to
`/api/projects/{id}/retry` without a body to reuse the previous choice, or send the same
shape to change it. A retry restarts engineering from approved inputs with a fresh budget.
It does not continue a partially executed SDK session.

| Mode | Policy |
| --- | --- |
| auto | Select independently for backend, frontend and each repair. Use native edits for routine work. If eligibility checks fail before assignment, use the native path and log the reason. |
| standard | Use only native implementation and repair even on SDK-enabled workers. |
| advanced | Require eligible OpenCode providers for all three coding roles and the worker image before clearing generated output. Keep agent design, review and validation in AgentForge. |

Policy version 1 uses explicit rules. A specialized capability such as payment processing
or interactive charts can select just one side. Real-time or collaborative behavior can
select both. Two broad signals also qualify. Thresholds are five entities, three roles,
four journeys, eight functional requirements or delivery entries, and six screens
(frontend only). Auto can escalate one rejected native edit and the existing bounded
build, test and journey repairs. Once an SDK assignment starts, failures stop the job.
There is no silent replay after a timeout, permission denial or invalid SDK output.
These thresholds are starting points. Compare acceptance rate, elapsed time, call counts
and provider spend on matched projects before claiming savings.

The durable job stores the requested mode, approved versions, decisions and release
evidence. GET `/api/projects/{id}/workflow` returns `execution_mode` and `harness`.
The Engineering view displays decisions from the latest job. Events use `engine_selected`.
SDK sessions remain available under `/executions`. All modes require completed stages,
a nonempty passing test suite, applicable approved journeys, contract checks, review,
security and five packages. New downloads verify the recorded SHA-256. Existing packages
without a harness record retain legacy handling. A zero journey count means no recorded
journeys were supplied. Passing checks do not prove every requirement was covered.

## Delivery and rollback

The repository workflow in .github/workflows/engineering.yml runs frontend builds and
backend tests with disposable Docker services and controlled SDK inference. Successful
version tags also build and archive the backend container with its checksum. Generated
applications include deployment/application-ci.yml. After review, copy it to
.github/workflows/application-ci.yml in a repository rooted at the extracted application.
It rebuilds the frontend, builds the application container, runs tests offline in a
derived image, and archives the runtime image on version tags. Keep deployment credentials
outside these jobs. Configure protected tags, artifact retention, environment approvals,
database recovery and promotion in the destination infrastructure. Neither workflow
publishes to an external registry or deploys to production.

To stop assigning new SDK work, disable the flag on workers and restart them after
draining active jobs. Retry failed engineering with Standard. Failed work is retained
for diagnostics until regeneration. Keep a separate verified previous release for
rollbacks. No live database or deployment is rolled back by AgentForge.

## Operator configuration

Keep `OPENCODE_ENABLED=false` for the original workflow. For a controlled rollout build and verify the worker before enabling it. The existing provider factory still resolves primary and per-agent overrides, including `LLM_PROVIDER_BACKEND_AGENT`, `LLM_MODEL_FRONTEND_AGENT` and `LLM_MODEL_DEBUGGING_AGENT`. Set overrides in the worker process environment. Keep the general agent fallback separate. In free-only mode the [routing profiles](../README.md#free-only-routing) take precedence. The SDK can switch once to a compatible allowlisted backup if the first prompt encounters a rate limit, exhausted quota or unavailable provider before receiving output. The relay never replays partial output or switches providers after a successful prompt. The free-only relay excludes OpenCode Console under its [harness restrictions](https://opencode.ai/docs/console/harnesses).

```dotenv
OPENCODE_ENABLED=true
OPENCODE_IMAGE=agentforge-opencode:2.5.1
OPENCODE_TIMEOUT=300
OPENCODE_MAX_CALLS=16
OPENCODE_JOB_MAX_REQUESTS=64
OPENCODE_MODELS='{"openrouter/nvidia/nemotron-3.5-lightning:free":[1000000,4096]}'
```

OPENCODE_MAX_CALLS limits model turns in each SDK session. OPENCODE_JOB_MAX_REQUESTS
limits SDK requests across the engineering job, including transport retries. The default
is 64 and the job stops on exhaustion. This count excludes the native agent calls and
does not establish a monetary spending limit.

The allowlist must cover each selected coding model. Keys combine the canonical provider name and the complete model ID. Values are the verified context size and an operator-selected output ceiling in tokens. The latter is capped by `LLM_CODEGEN_MAX_TOKENS`. The example uses the model tested via OpenRouter. Set its provider and model through the existing settings. Check current availability and terms before rollout. The list does not change the primary model. Defaults are empty and disabled. Avoid routing a generic `LLM_API_KEY` across different vendors. Prefer each provider's dedicated key.

| Provider | Configuration and compatibility | Evidence |
| --- | --- | --- |
| OpenRouter | `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`. Use a [tool-capable route](https://openrouter.ai/docs/guides/features/tool-calling). The relay requires route parameter support. | The [models endpoint](https://openrouter.ai/api/v1/models) reported context 1,000,000, maximum completion 65,536 and tools for `nvidia/nemotron-3.5-lightning:free`. Native structured outputs were not listed. Live streaming and source editing were tested with a 4,096-token ceiling. This was an OpenRouter call. |
| OpenCode Zen | `OPENCODE_ZEN_API_KEY`, `OPENCODE_ZEN_BASE_URL`. The repository defaults to `https://opencode.ai/zen/v1`. The [current catalog](https://opencode.ai/docs/console/models/) lists `https://opencode.ai/inference/openai/v1` for chat models such as `deepseek-v4-pro`. Explicitly configure the applicable base and model. | Offline request tests only. Legacy URL availability, tool behavior, structured mode and limits require an account-specific live check. Responses-only and Anthropic endpoints are incompatible with this relay. |
| NVIDIA Build | `NVIDIA_API_KEY`, `NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1`. Select a model with documented streaming and function tools, for example [openai/gpt-oss-20b](https://docs.api.nvidia.com/nim/reference/openai-gpt-oss-20b-infer). | Offline request tests only. Confirm limits, entitlement, tool format and any structured-output support for the exact deployment. |

The [custom provider](https://opencode.ai/docs/providers) inside the container is a keyless loopback bridge. Python constructs only `POST <configured HTTPS base>/chat/completions`, chooses the bearer key and model, and forwards messages, approved tools and the output cap. No redirects, forwarded headers, arbitrary URL or SDK-selected model. The editor requires SSE, tool deltas and the terminal `[DONE]` marker. It does not require JSON schema mode. Other agents retain their Pydantic validation. Project instructions and selected code are disclosed to the configured inference vendor. Review data handling and quota policies before enabling it.

## Execution, failure and security boundaries

- The active engineering job, project, lease, owner approval and pinned prototype must agree. The owner-only API starts the job. The orchestrator constructs the assignment. The host receives selected source strings and design data over stdin. Each attempt gets a unique container and disposable directory. No shared checkout, Docker socket, provider keys, cache, database URL or credential volume enters the container.
- The worker uses [Docker network isolation](https://docs.docker.com/engine/network/drivers/none/), non-root UID/GID 1000, read-only root, no capabilities, no new privileges, a 256 MiB temporary filesystem, one CPU, 1 GiB RAM and 160 processes. A private loopback inference bridge communicates with Python via framed stdio. No host port is published. Budget separately for the existing validator image, PostgreSQL, Redis and each concurrent workflow.
- [Permissions](https://opencode.ai/docs/permissions) deny by default. [Policies](https://opencode.ai/docs/policies) limit permission checks to read/edit and the local provider. Python only advertises read, write and edit. Unexpected permission requests emit `waiting_for_permission`, then fail with `permission_denied`. There is no public grant endpoint. Execution cannot weaken these rules through the frontend.
- Candidate files are limited to `backend/*.py` or `frontend/src` TypeScript, TSX and CSS. The adapter checks canonical roots, symlinks, hardlinks, Windows path forms, duplicate paths, known secret patterns, existing static safety rules and Python syntax. It rejects deletions, empty changes and unsuccessful edits. Limits include 5 MB selected source, 300 KB prompt, 40 changes and 2 MB output. Only validated edits reach the existing file writers. The execution artifact map contains SHA-256 of candidate UTF-8 text, before host line-ending conversion.
- Build, pytest and browser checks continue in separate offline containers. Generated code remains untrusted after validation. Keep the workspace volume writable only by trusted AgentForge services. A process with independent host write access could race filesystem checks. Container isolation relies on the runner kernel and daemon. Use a dedicated, patched runner and [protect its credentials](https://docs.docker.com/engine/security/protect-access/). Never mount the daemon socket in generated workloads.
- The worker checks cancellation and lease changes at approximately half-second intervals during inference. The wall clock covers startup, SDK calls and backoff. On abort the parent closes stdin and removes the exact named container. An internal watchdog bounds orphan lifetime. Normal shutdown closes the event stream and embedded host. Session state disappears with the container.
- Explicit 429 and 503 rejections and connect failures receive at most three retries, further limited by `LLM_MAX_RETRIES`. Exponential delays respect short numeric Retry-After values. Longer or unsupported delays stop the task. Authentication, rejected models, interrupted streams, unexpected protocol messages, invalid output and lost workers stop the assignment. Partial streams and ambiguous prompts are never automatically replayed. See [provider streaming errors](https://openrouter.ai/docs/api_reference/errors-and-debugging).
- A unique lease and assignment pair fences duplicate dispatch. On PostgreSQL a replacement worker reacquires the project lock, cleans the abandoned container, marks the running execution failed and interrupts the job. If cleanup is unconfirmed, inspect the dedicated runner for the recorded workspace name. The existing owner retry starts a new lease and rebuilds from approved inputs. There is no mid-session resumption. SQLite is for local development and lacks distributed crash recovery. Candidate validation, file materialization and final publication are distinct stages. A crash between them can leave partial workspace files. A completed SDK row never releases a ZIP or marks the project accepted.

## API and deployment

No existing route or response schema was removed. The normal sequence uses `POST /api/projects/{id}/prototype/approve` followed by `POST /api/projects/{id}/engineering/start`. Use the same authenticated project owner for these calls.

| Method and project path | Behavior |
| --- | --- |
| GET `/api/projects/{id}/executions?limit=50` | Newest first, up to 200. Includes execution ID, project ID, agent role, task ID, assignment, session and workspace IDs, provider/model, times, status, retries, call count, tool states, sanitized error and artifact hashes. |
| GET `/api/projects/{id}/events/stream` | Existing SSE with replay cursor. `opencode_*` events carry execution and task identifiers in `payload`. Tool inputs, raw prompts, responses and keys are excluded. |
| GET `/api/projects/{id}/workflow`, `/agents`, `/logs`, `/testing`, `/debugging` | Existing project status, agent history and independent validation evidence. |
| POST `/api/projects/{id}/cancel` and `/retry` | Workflow-level control. Terminal execution states are completed, failed, cancelled and timed_out. Running and waiting_for_permission are nonterminal. |

1. Provision PostgreSQL, Redis and shared workspace/RAG volumes as in the existing production compose file. Use Python 3.11 and a Linux Docker daemon. Build both images on the execution daemon or transfer their verified digests there. Runtime pulls are disabled.
2. From the repository root run the following commands against the runner.

```sh
docker build -t agentforge-runtime:5 docker/sandbox
docker build -t agentforge-opencode:2.5.1 docker/opencode
```

3. Back up the database. Apply `0004_engineering_executions` with `python -m alembic upgrade head` from `backend` using the deployment environment, or let the single FastAPI startup perform migrations before starting workers. Configure the existing runner overlay with `SANDBOX_DOCKER_HOST` and `SANDBOX_CLIENT_CERTS`. Supply the existing production secrets and explicit model allowlist through server-side configuration.
4. Run the tests below before enabling on a dedicated worker pool. Use the same feature settings on workers sharing a queue. Start the services with `docker compose -f docker-compose.prod.yml -f docker-compose.runner.yml up --build -d`. Confirm `/ready` and run a canary. General readiness alone does not certify this image or provider.
5. To roll back, drain or cancel in-flight jobs, disable `OPENCODE_ENABLED` and restart workers. Retain the additive table for history. Do not downgrade a live database while the new backend is running.

## Verification on 15 December 2026

Tests used Windows, Python 3.11.9, Linux containers on Docker Desktop and the existing `agentforge-runtime:5` validator. No production database, user project or Manus source was used as an SDK input.

| Check | Evidence and limits |
| --- | --- |
| Final integration suite | **38 passed** in 215.77 s on the final image, including 32 adapter tests and 6 Docker cases. The controlled provider splits JSON across frames and delays the SSE terminator. This suite overlaps the broader regression run. Do not add the totals. |
| Backend regression | 160 passed, 5 skipped in 706.93 s with the pinned backend requirements. This run preceded the last stream-handling changes. Two skipped Chromium tests passed separately using the installed Playwright 1.63, along with the Manus OpenAPI contract test. The SDK live test ran separately. The two existing live ML and classifieds prototype tests were not enabled. |
| Real SDK and PostgreSQL | A disposable PostgreSQL 16 database ran the migrations. The FastAPI approval and engineering path created three distinct SDK sessions. Controlled upstream tool calls changed the generated backend and frontend, deliberately introduced a runtime failure and repaired it. Independent pytest failed then passed. Review, security and all five downloads were checked. Model-based design and verdicts used the test provider. |
| Isolation and recovery | Parallel hosts rejected out-of-scope writes and returned different contents for the same relative filename. Cancellation and deadline expiry removed their containers. Redispatch after a simulated Python worker loss removed a real abandoned SDK container. The test replayed the recorded events over the owner-authenticated SSE route. Tests used fakeredis. |
| Live OpenRouter | The free model edited a synthetic Python function through the SDK. The Testing Agent checked positive, negative, zero and fractional inputs in the separate validator. One repeat failed during relay shutdown after a tool call. The bridge now drains trailing frames, and a live rerun passed. This does not establish provider availability or production success rates. |
| Build and configuration | Strict TypeScript check passed against the final image. Bun audit found no published vulnerabilities in 367 checked packages at test time. This does not cover the base OS. The production Compose and runner overlay passed configuration validation. No production deployment or remote TLS daemon was tested. |

## Reproduction

From `backend` install the pinned requirements. Have local images for both workers and `postgres:16-alpine`. The integration fixture starts its own temporary PostgreSQL on a random loopback port. It uses the local Docker context. Use a separate test environment from production.

```sh
python -m pytest tests/test_opencode.py -q
VERIFY_OPENCODE=1 python -m pytest tests/test_opencode_docker.py -q
VERIFY_OPENCODE=1 VERIFY_OPENCODE_LIVE='openrouter/nvidia/nemotron-3.5-lightning:free' \
  OPENCODE_MODELS='{"openrouter/nvidia/nemotron-3.5-lightning:free":[1000000,4096]}' \
  python -m pytest tests/test_opencode.py tests/test_opencode_docker.py -q
```

The live test sends only a synthetic doubling function to the explicitly selected provider and executes independent numeric assertions in the offline validator. Live provider tests can consume quota. Set the provider-specific key securely before running. The broader workflow integration uses controlled model responses to make the failure and repair deterministic.
