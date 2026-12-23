# AgentForge conference demonstration

## What the demonstration establishes

A person describes an application, reviews a prototype, requests a change and approves one version. AgentForge then runs engineering, testing, review and packaging. An approval is a deliberate human decision. Packaging produces a deployable artifact. Public hosting and operations require a separate deployment.

## Prepare the machine

Use Python 3.11, Node 22, Docker with Linux containers and a modern browser. From the repository root in a fresh virtual environment, run the following once. On the prepared conference laptop the dependencies and local build already exist.

```powershell
python -m pip install -r backend/requirements.txt
npm ci --prefix frontend
docker build -t agentforge-runtime:5 docker/sandbox
python scripts/conference.py --mode rehearsal --build --smoke
```

For live inference configure private provider credentials in the repository root .env. Check the free pool with `python scripts/conference.py --mode live --check`. This checks configuration and the local runtime image only. Confirm quota by actually generating a project ahead of the talk. See [OpenCode](OPENCODE.md) for the optional engineering service.

### Optional local free accounts

Set GROQ_API_KEY and GEMINI_API_KEY in the ignored root .env file. Enable FREE_GROQ or FREE_GEMINI only after confirming that billing is disabled for the corresponding account. These development routes use Groq Qwen 3.8 27B and Gemini 3.5 or 3.1 Flash-Lite. They can receive application inputs and source code. Local request limits do not enforce the provider billing plan. Rehearsal uses neither key.

To reserve SandBase as a second fallback, set SANDBASE_API_KEY and FREE_SANDBASE=true in the server environment. Only the DeepSeek V4.1 Flash and Flash 1214 identifiers ending in `:free` are accepted. They share one account budget (default 4 requests per minute and 20 per rolling day). A request tries at most one of these identifiers. SandBase can receive inputs earlier if fewer than two other routes are available. When the reserve is eligible, the pool divides the remaining time among untried routes. Rate limits or outages can still interrupt generation. Set FREE_SANDBASE=false to disable this reserve. Restart the worker after configuration changes.

The live agent pool ranks models by role, recent usage and availability. It prefers separate providers within three attempts and a shared deadline. Analysis allows up to 35 seconds per request. Temporary outages, quota responses and invalid structured responses can trigger failover. Authentication failures, policy blocks and unknown invalid requests remain visible. OpenCode SDK model selection remains separate.

## Present the workflow

1. Run `python scripts/conference.py --mode rehearsal` for scripted model responses, or `python scripts/conference.py --mode live` for real free-provider inference. Announce the mode. Each has its own local project database. Use Ctrl+C to stop both services. Sign in again after restarting.
2. Open http://localhost:3000 and register a dedicated demonstration account. Create **Library intake**, keep Auto selected and enter “Track library book arrivals, inventory and member loans.”
3. Show the analysis and plan. Generate the prototype and navigate its screens. Request “Include a screen showing returned books.” Inspect the change before approving version 2. Reject it if the change is missing.
4. Show agent history, engine decisions and actual test results. Download the evidence JSON and application ZIP. Compare the archive hash using `Get-FileHash -Algorithm SHA256 <archive.zip>` against latest_engineering.packages.full for the complete bundle or latest_engineering.packages.application for the application-only ZIP.
5. Open the generated app, register inside it, sign in, create a record and revisit the list. The isolated preview uses temporary data. Reloads and tabs share the same sandbox for the same project, build and AgentForge login. Reopen within 15 minutes after closing the last tab. Sessions end after two hours, 10,000 requests or a server restart. Use sample data only. Use the exported PostgreSQL app to demonstrate durable storage.
6. If a provider fails, show the failed stage and switch to a previously verified rehearsal if one is available. Identify a recorded run as such. The rehearsal uses scripted model outputs and real workflow orchestration, compilation, sandbox tests and packaging.

## Verify automatic feedback handling

On a new project, describe a room directory. After version 1 is ready, ask to choose a time slot, confirm a reservation, and cancel it. Inspect the new steps and both versions before approving. The live path checks common interaction requests for repeated steps and missing slot selection. One redesign is allowed. A browser failure triggers a patch and then a fresh behavior implementation against the same saved checks. If verification still fails, approval remains blocked. These checks cannot prove every detail of arbitrary feedback.

From backend, run `python -m pytest -q tests/test_autonomous_revision.py` with Docker. The deterministic tests simulate stale model designs and a repeated failing script. To exercise configured free providers separately in PowerShell, set `$env:VERIFY_LIVE_REVISION="1"` and run `python -m pytest -s tests/test_autonomous_revision.py::test_live_fresh_revision`. This uses disposable storage and consumes provider quota. It stops before approval.

## Interpret the release checks

The planning page shows the requirement IDs mapped to each review criterion and the reasons for deferred checks. A local plan uses the validated analysis. Review the scope before approving. Complex briefs and revisions still require model availability.

For supported two-field equipment lending plans, the native compiler supplies the architecture, data model, API validation, React desk and a lifecycle test. Active tags are unique across accounts. A user can view and return their own loans. A team-wide borrower directory or delegated returns require additional authorization design. Advanced mode still requires the SDK. Live integration, review and security checks can block delivery when providers are unavailable.

When a generated app has no approved interaction steps, the platform attempts a separate create-and-reopen browser check on a compatible record screen. This check uses a fresh browser context with only the session identity. It is reported separately from approved journeys. An absent record check means that no compatible screen was selected.

## If a provider stops responding during review

Keep the worker running while the workflow shows a provider wait. The worker can retry the interrupted inference against the same generated files within the configured retry allowance. A pool timeout has at most one scheduled recovery per job. Once the job fails or the worker exits, do not assume that restarting engineering resumes at review. A failed review or unavailable security audit leaves the delivery unverified. Switch to the clearly labeled rehearsal for a time-limited presentation.

## One-week release schedule

| Day | Deliverable | Exit check |
|---|---|---|
| 1 | Freeze a candidate and keep a copy of source, ZIP and evidence | Hash matches the archive |
| 2 | Choose the host, rotate credentials, configure DNS and TLS | No credentials in the bundle or logs |
| 3 | Provision the isolated runner and staging stack per the [cloud handoff](CLOUD.md) | Web, worker, database, queue and runner all reachable |
| 4 | Run fresh live briefs from two separate accounts | Verify ownership, review gate, generation and download on the public origin |
| 5 | Verify generated app behavior independently | Record failures, retry counts, expected versus observed results and latency |
| 6 | Rehearse backup restoration and rollback, test venue network and projector | A timed demo and offline artifacts are available |
| 7 | Freeze changes, recheck readiness and present | Disclose execution mode and any skipped stages |

## Reproduce the checks

- `python scripts/verify_release.py` builds a disposable production Compose stack and checks service readiness and authentication. It uses a placeholder provider key and performs no inference.
- `python scripts/verify_infrastructure.py --export` exercises the scripted worker lifecycle and exported application in Docker.
- `python frontend/verification/workflow.py` exercises the browser workflow with a built frontend and local browser. Follow the environment setup in the CI workflow.
- For the separate live check, from backend set VERIFY_LENDING=1 and run `python -m pytest -s tests/test_lending_live.py::test_lending_live`. By default the test stops at review. Set VERIFY_LIVE_DELIVERY=1 as well to approve only that synthetic project, build it, run its approved browser journeys, and verify the application archive. This test uses zero scheduled provider recoveries so availability failures surface promptly. Development-only routes require explicit VERIFY_DEVELOPMENT_ROUTES=1 and corresponding configuration.

For the paper, keep the prompt, build identifier, mode, engine decisions, model IDs, failures, timing, manual changes and independent acceptance tests for every trial. Report scripted and live runs separately. A green generated test suite does not establish complete requirement coverage. Benchmark multiple domains and repeat trials before claiming a reliability rate.
