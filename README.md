# AgentForge

AgentForge turns a software brief into a plan and interactive prototype. Review the prototype, request revisions, then approve a version to start application engineering. The pipeline generates source, builds the frontend, runs tests and packages the result as a ZIP. Deployment to a public server is a separate step.

**Start with local mode.** It runs supported private record applications without an API key. Rehearsal mode uses simulated AI responses. Live mode sends requests to configured providers and depends on their availability.

## 1. Install the prerequisites

- Git, Python 3.11 with pip and venv, and Node.js 22 with npm.
- Docker Desktop with Linux containers on Windows or macOS, or Docker Engine on Linux. Start Docker before running the checks.
- Internet access for the initial package and image downloads. No GPU, external Redis or PostgreSQL service is required for the local launcher.

Clone the repository and stay in its root unless a step says otherwise.

```sh
git clone https://github.com/BharathReddyRamasani/agentforge.git
cd agentforge
```

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If activation is blocked, use `.venv\Scripts\python.exe` in place of `python` from the repository root.

**macOS or Linux**

```sh
python3.11 -m venv .venv
source .venv/bin/activate
```

**All platforms** — install the Python dependencies, install the locked frontend dependencies and build the isolated runtime.

```sh
python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
docker info
docker build -t agentforge-runtime:5 docker/sandbox
```

## 2. Run AgentForge

Build the frontend and check that the API and web server can start. The smoke check shuts both down automatically.

```sh
python scripts/conference.py --mode local --build --smoke
python scripts/conference.py --mode local
```

Open [AgentForge](http://localhost:3000), register a local account and sign in. The [API readiness endpoint](http://localhost:8000/ready) and [interactive API docs](http://localhost:8000/docs) run on port 8000.

1. Create a project and enter `Build an inventory tracker with fields code, name, location and status.`
2. Select **Analyze Requirements**, review the plan and generate a prototype.
3. Try adding and searching for a record. Optionally request `Add field notes` and review the revision.
4. Approve the desired version and start engineering in Auto mode. Check the test evidence and download the application ZIP after completion.

Local generation supports private trackers, directories, catalogs and registers with two to six named text fields. The first field identifies each record per account. Use underscores in multiword field names. Other requirements may need live AI.

Press Ctrl+C to stop both services. Each mode keeps its own database and workspaces under `tmp/conference/<mode>/`. Preserve that directory to keep local projects. Sign in again after restarting. Rebuild with `--build` after frontend changes.

## 3. Choose another mode when needed

Stop the current launcher before switching modes.

| Mode | Command | What to expect |
| --- | --- | --- |
| Local | `python scripts/conference.py --mode local` | Deterministic generation for supported briefs |
| Rehearsal | `python scripts/conference.py --mode rehearsal` | Scripted model outputs with real builds and validation |
| Live | `python scripts/conference.py --mode live` | Free-pool routing with actual model requests |

For live mode only, copy the root `.env.example` to `.env` if you do not already have one. Use `Copy-Item .env.example .env` in PowerShell or `cp .env.example .env` on macOS/Linux. Set `OPENROUTER_API_KEY` in that private file, retain `LLM_FREE_ONLY=true` and `EMBEDDING_PROVIDER=tfidf`, and use an account without paid billing. Never commit credentials or put them in a `NEXT_PUBLIC_` variable. Live providers may receive requirements and generated source. Use synthetic data for evaluation.

Run `python scripts/conference.py --mode live --check` to check configuration and local prerequisites without sending an inference request. This does not verify remaining quota. See [routing and recovery](PLATFORM_RELIABILITY.md) and [optional providers](docs/CONFERENCE.md).

## 4. Test your checkout

Run the following commands from the root in the activated environment. Tests use disposable storage. Leave live verification flags unset to avoid consuming model quota.

**Fast checks** exercise scheduling, provider routing and source edits.

```sh
python -m pytest -q backend/tests/test_platform_resilience.py backend/tests/test_free_routing.py backend/tests/test_source_edits.py
```

**Full backend and browser checks** require the Docker image above, Playwright and Chromium. Build the frontend first using the smoke command in step 2. The UI verification script starts temporary services and exercises registration, review, approval, engineering and download.

```sh
python -m pip install playwright
python -m playwright install chromium
python -m pytest -q backend/tests
python frontend/verification/workflow.py
```

On Linux with missing browser libraries, use `python -m playwright install --with-deps chromium`. Optional infrastructure and OpenCode checks have additional requirements in [CI](.github/workflows/engineering.yml) and [the OpenCode guide](docs/OPENCODE.md).

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Port already in use | Stop the previous launcher or free ports 3000 and 8000. |
| Docker daemon or image unavailable | Start the Linux container engine, run `docker info` and rebuild `agentforge-runtime:5`. |
| Missing frontend build or wrong API address | Run `npm ci --prefix frontend` and repeat the smoke check with `--build`. |
| Brief unsupported locally | Try the example above or switch to live mode for custom functionality. |
| Provider rate limit | Respect the reported retry interval. Changing a local request limit cannot increase the vendor quota. |

## Repository guide

| Directory | Contents |
| --- | --- |
| `backend/app/` | FastAPI routes, agents, workflow orchestration, code generation and workers |
| `backend/tests/` | Regression tests, fixtures and integration tests |
| `frontend/` | Next.js interface and browser verification |
| `docker/` | Runtime sandbox, service images and optional engineering worker |
| `scripts/` | Local launcher, release checks and infrastructure tools |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [API](docs/API.md), [deployment](docs/DEPLOYMENT.md) and [cloud setup](docs/CLOUD.md) |

## Engineering reference

### Interactive prototype previews

The prototype agent uses planned screens, representative data and structured
journeys to render a standalone HTML file. Open the preview in AgentForge or
open the generated `prototype/vN/index.html` directly. Use the screen menu
and Back button to move between sections. On narrow screens the menu scrolls
horizontally. Use fictional credentials. Refreshing resets simulated data.

For simple lists the journey designer can specify `local_actions` with a
button, input fields, operation (`add`, `search`, `reset`) and output target.
The renderer supplies responsive styling, navigation and form controls.
Compatible five-screen classifieds plans can use the local marketplace
components. Other business logic can still require a model call.

The browser gate exercises each planned navigation link and all primary
journeys at 390 and 1280 pixels before review. A failed check blocks approval.
Retry can reuse journey designs when the requirement and plan versions match.
The offline preview does not establish production authentication, persistence
or external integrations. Those belong to the engineering stage.

This checkout includes a Next.js frontend and a FastAPI backend with PostgreSQL,
Redis and background workers. See the frontend contract in
[`docs/FRONTEND_BACKEND_CONTRACT.md`](docs/FRONTEND_BACKEND_CONTRACT.md).

## Architecture

The [optional OpenCode worker](docs/OPENCODE.md) can implement approved backend and
frontend changes and repairs. AgentForge retains approval, validation and packaging.
After approval leave **Auto** selected for per-task routing, select **Standard** for
native edits only or **Advanced** to require OpenCode. Retries remember this choice.
The operator must enable the worker and build its pinned Docker image for SDK tasks.
See the [engineering policy and delivery checks](docs/OPENCODE.md#engineering-modes).

### Free-only routing

Set `LLM_FREE_ONLY=true` to use the tested routes below. This setting takes
precedence over legacy model overrides and the generic fallback. Use dedicated
server-side keys. Never put credentials in frontend environment variables.

See the [platform reliability plan](PLATFORM_RELIABILITY.md) for routing choices,
effective time limits, demo coverage and test commands. Role profiles are defined in
`backend/app/agents/llm/free.py`. Eligibility depends on deployment mode and keys.

Each request ranks eligible routes by task fit, recent usage, shared budget and
provider health. The first backup favors a different provider and model when
possible. Native inference can try up to three routes for recoverable errors.
Authentication failures stop the call. See `backend/app/agents/llm/free.py` for
the full profiles and exact model IDs.

NVIDIA Build requires `FREE_NVIDIA_BUILD=true`, `APP_ENV=development` and
`NVIDIA_API_KEY`. Production defaults to OpenRouter with `OPENROUTER_API_KEY`
and free variants of Lightning, Flint, Ultra and Super VL.
These share one account limit. A provider outage can exhaust all options.
Only exact endpoints, dedicated credentials and allowlisted models are eligible.
OpenRouter also receives zero price ceilings. Embeddings use local TF-IDF.
Gemini billing cannot be inferred from a models listing. The
[Console harness policy](https://opencode.ai/docs/console/harnesses) restricts
free Console access. The AgentForge relay excludes Console even if a key is set.

The OpenCode SDK has an additional model allowlist. Use the following after
building the pinned worker and testing access. One compatible backup may
take over after an eligible rejection of the first prompt before output.
After the first response, the session stays on the selected provider.

```dotenv
OPENCODE_ENABLED=true
OPENCODE_MODELS='{"openrouter/nvidia/nemotron-3.5-lightning:free":[131072,4096],"openrouter/recursive/flint-v1.1:free":[131072,4096],"nvidia/nvidia/nemotron-3.5-lightning-30b-a3b":[131072,4096],"nvidia/qwen/qwen4-35b-a3b":[131072,4096],"nvidia/minimaxai/minimax-m3.1-flash":[131072,4096]}'
```

Apply Alembic migration `0005_provider_windows` before enabling updated PostgreSQL
workers. SQLite development startup creates the table. A rolling minute and
24-hour request budget is shared by every project and model per provider in
one database. Each HTTP attempt including SDK retries atomically reserves
both a provider slot and a model slot (`FREE_MODEL_RPM=5` per provider/model).
The defaults are 15/minute and 32/day for OpenRouter, 8/minute and 120/day
for NVIDIA. These are operator limits. They do not guarantee vendor capacity.
Confirmed OpenRouter depletion pauses that route until its reported reset.
Usage outside this database may exhaust provider limits earlier.

Before public rollout, rotate exposed credentials, provision production PostgreSQL
and Redis, review data processing terms for user source code, and load-test
against the chosen provider capacity. A shared free pool can be exhausted by
a single project. It provides no guaranteed throughput.

### Provider recovery

The free pool owns up to three attempts across all routes, including output
corrections. It disables nested HTTP retries. Outside the pool, configured
primary and fallback providers use their own bounded HTTP retries. One probe
per worker tests a circuit after cooldown. No extra health prompts are sent.
Authentication and policy failures stop the request. A context overflow can
move to another eligible route.

| Environment setting | Default | Purpose |
| --- | --- | --- |
| `LLM_MAX_RETRIES` | 2 | Additional HTTP attempts outside the native free pool |
| `PROVIDER_COOLDOWN_SECONDS` | 30 | Minimum circuit cooldown after exhausted transient errors |
| `PROVIDER_RECOVERY_SECONDS` | 30 | Initial delay before retrying a task, doubled with jitter |
| `PROVIDER_RECOVERY_ATTEMPTS` | 3 | Shared recovery budget per job, zero disables delayed retries |
| `FREE_JOB_INITIAL_REQUESTS` | 60 | Initial native free requests per engineering job |
| `FREE_REPAIR_INITIAL_REQUESTS` | 15 | Initial repair requests included in the total |
| `FREE_JOB_MAX_REQUESTS` | 120 | Hard ceiling for native requests, including retries |
| `FREE_REPAIR_MAX_REQUESTS` | 30 | Hard ceiling for repairs within the total |

The project page shows current usage, allowances, ceilings, extensions and saved designs for the latest job that used native free inference. A local quota rejection consumes no request. Attempts dispatched to a provider count even on timeout. Other job types retain ceilings of 48 total and 10 repairs. Existing lower maximum overrides take precedence. To enable the new defaults on installations that copied the old sample, review the two maximum settings in `.env` and restart the API and workers.

See [inference routing and recovery](INFERENCE_RELIABILITY.md) for per-stage deadlines, checkpoint behavior, aggregate reporting and optional local repair.

The worker respects Retry-After. A released job can wait up to 24 hours. A job
holding a worker can wait up to five minutes per recovery. Longer waits end
automatic recovery. See [automatic recovery](AUTOMATIC_RECOVERY.md) and the
[shared application specification](SHARED_APPLICATION_PLAN.md). On upgrade, set any
existing `SANDBOX_IMAGE` override to `agentforge-runtime:5`, rebuild the image and
restart the API and workers before processing jobs. GET `/api/projects/{id}/workflow` includes `provider_wait` with
a Unix timestamp in seconds, attempt and limit. The existing cancel endpoint interrupts
a pending wait. Workers must run continuously to pick up due jobs.

Analysis, planning, initial prototype generation and saved browser repairs can release
the worker while waiting. Saved prototype repairs reuse the same candidate, input
versions and remaining repair count. Before a candidate exists, partial generation
may repeat. Engineering and feedback without a saved candidate retry the individual
inference in the running worker to avoid repeating workspace writes. A worker crash
during such an active operation requires interruption recovery. OpenCode sessions
retain their own provider pinning, request budget and failure handling.
Drain older workers before rollout so they cannot claim new jobs using old routing.
The scheduler uses existing workflow job columns. No schema migration is required.

```
Next.js frontend          ──REST/SSE──▶ FastAPI backend (:8000)
                                            ├─ 14 agents (analysis→deployment)
                                            ├─ Central Orchestrator (state machine + jobs)
                                            ├─ RAG (per-project vector memory)
                                            ├─ PostgreSQL (workflow, execution history, Alembic)
                                            ├─ Redis (job queue + events; auto fallback)
                                            └─ Worker (thread locally / service in compose)
```

### Full application preview

Open a completed application's Results view or use Open in New Tab. Register a sample account inside the generated application if it requires authentication. AgentForge account credentials are separate.

The API process shares one offline Docker runtime per owner, AgentForge login, project and build. Refreshing or opening another tab can restore the generated sign-in and saved records. Unsaved forms and the current screen can reset. An interrupted write is never automatically replayed. Check its result before submitting again.

The temporary runtime allows six attached tabs, up to 10,000 application requests and two hours of lifetime. Closing the final tab starts a 15-minute grace period. Opening more previews under capacity pressure may retire your own detached runtime sooner. Each API process allows four runtimes and at most two per owner. A rebuild, change of login or server restart can require a new sandbox. Use sticky routing to a single API process for preview continuity. Durable deployments require a separately deployed app and database.

To exercise the actual Docker and Chrome bridge with a disposable app, run from backend with Chrome, Playwright and the version 4 Docker image installed.

~~~powershell
$env:AF_BROWSER_TEST = "1"
python -m pytest -q tests/test_preview_continuity.py tests/test_conference.py tests/test_preview.py
~~~
