# AgentForge inference reliability

## Decision and implementation plan

1. Use deterministic compilers for supported work. For custom work, rank eligible free models separately for reasoning, prototype design, engineering, repair, review and routine tasks. Keep one shared quota ledger. A fixed pair can fail together, and dedicated provider accounts per stage would strand available capacity.
2. Bound each call. Rank by task fit, recent performance and quota pressure. Exclude cooldowns and prefer an independent fallback. Give recently successful routes a bounded ranking benefit weighted by sample count and latency. Decay it by half every 15 minutes. A transient API failure pauses the affected route for at least 30 seconds. Persist task, provider, model, sample count, failures, mean latency and a decaying penalty. Keep prompts and account identifiers out of this table.
3. Plan native free frontend and backend inputs above 24,000 UTF-8 bytes before inference. Group approved journeys into at most four ordered increments, keeping consecutive examples of the same component together. Split long single flows only at a complete action and result boundary. Keep unsplittable work intact. Scope controls to each request and preserve the schema, requirements, current edits and API signatures. Use exact local arithmetic widgets when a separate implementation increment remains.

   Validate edits in memory. Check source boundaries, Python syntax, safety and cumulative UI bindings. Allow two targeted corrections per increment within job limits. Save intermediate structured edits up to 512,000 bytes per checkpoint. Match project, approval versions, schema, provider mode, inputs and scaffold before reapplying saved edits. The immediately preceding failed engineering job can supply a matching checkpoint. The complete build, integration, browser, review and ZIP checks still run.
4. On a retryable outage, release the worker for replayable native stages with saved upstream designs. Pin approved versions and check the reviewed HTML. Rebuild from the scaffold, reuse only matching design fingerprints and rerun verification. Preserve job and repair counters. Keep active patch or tool work in place for short waits. Crash recovery during arbitrary filesystem mutations remains outside this guarantee.
5. Verify on disposable fixtures before rollout. Monitor real latency and reliability by task before adjusting caps.

## Free-pool ceilings in seconds

| Work | Per attempt | Shared pool |
| --- | ---: | ---: |
| Analysis | 45 | 120 |
| Plan or revision | 60 | 180 |
| Prototype design | 45–75 | 180 |
| Prototype implementation | 45–120 | 300 |
| Architecture, database, integration, review, security | 90 | 240 |
| Frontend or backend | 90–150 | 360 |
| Tests or diagnosis | 120 | 300 |
| Documentation or deployment | 60 | 180 |

Lower LLM_TIMEOUT and FREE_POOL_BUDGET_SECONDS settings take precedence. The remaining deadline is divided among remaining routes. Large code, test generation, journey design, prototype implementation and diagnostic calls above an estimated 6,000 input tokens use at most two routes. Each batch has its own pool deadline. All attempts remain subject to the job ceiling.

The default timeout cooldown is 180 seconds. Provider reset signals, quota windows and circuit breakers also apply. The default three delayed recoveries use 30, 60 and 120 seconds plus jitter and honor longer provider waits. One pool-timeout retry is allowed per unchanged progress point. Replayable queued frontend and backend stages may take a second delayed retry after at least the configured timeout cooldown. The shared job cap always applies. Released jobs can wait up to 24 hours per recovery, in-place jobs up to five minutes. A wait above the applicable cap or an exhausted budget ends automatic recovery. Validation failures remain visible.

## Operations

Use LLM_FREE_ONLY=true and enable only eligible free accounts. Logical pools share provider limits. Deployment mode further restricts provider eligibility. Restart workers and API together. Apply Alembic revision 0007_route_performance for managed databases. The local SQLite launcher creates missing tables at startup.

From backend with DATABASE_URL pointing to the intended database, run the following read-only report.

```sh
python -m app.agents.llm.benchmark
```

The CSV summarizes recorded provider calls including failed calls. Success means an accepted provider response. Track end-to-end completion separately. A fresh database returns only column headings. Before wider release, measure representative concurrent workloads and real provider availability. Test starvation, throttling and cancellation with the target worker count.

Optional local diagnosis requires a trusted absolute LOCAL_REPAIR_GGUF path and llama-cpp-python installed in the backend environment. LOCAL_REPAIR_GPU_LAYERS defaults to 0. Set a positive layer count only with a compatible GPU build and measured memory headroom. A single small diagnostic can run per process for up to 25 seconds. Only changes to supplied source files that pass static checks proceed to normal verification. Unavailable or invalid local results fall through to the configured free pool. This option is off by default and does not download weights.

## Regression checks

Run from backend with Docker and the AgentForge sandbox image available. These tests simulate providers.

```sh
python -m pytest -q tests/test_phase_routing.py tests/test_incremental_engineering.py tests/test_generation_parts.py tests/test_hybrid_pipeline.py tests/test_automatic_repair.py tests/test_shared_ui.py tests/test_release_contracts.py
python -m pytest -q tests/test_free_routing.py tests/test_platform_resilience.py tests/test_provider_recovery.py tests/test_output_recovery.py tests/test_adaptive_budget.py tests/test_llm_providers.py
```

## Free capacity and local repair rollout

Use the repository root .env on the backend host. Keep LLM_FREE_ONLY=true. The conference launcher sets it in live mode. All native free-pool roles share one database. The separate SDK path retains its existing provider restrictions.

1. For Groq on a development host, set FREE_GROQ=true and GROQ_API_KEY from https://console.groq.com/keys on the free plan. Qwen and GPT-OSS 20B/120B share conservative ceilings of 10 requests/minute, 100/day, 8,000 estimated tokens/minute and 200,000/day. Lower configured request limits win. Large structured prompts prefer other providers. A local rejection can release a fallback slot. Check your account limits at https://console.groq.com/docs/rate-limits.
2. For Cloudflare, use a Workers Free account without paid billing or prepaid credits. Revoke exposed tokens. Create a Workers AI token in the Cloudflare dashboard scoped to inference on the chosen account. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN locally, then set FREE_CLOUDFLARE=true. Only allowlisted Qwen Coder 32B and GPT-OSS 20B/120B routes are available. The router limits usage to 4 requests/minute, 50 per rolling day and 9,000 estimated neurons per UTC day. An account-wide 429 pauses its routes. Pricing and access can change. Check https://developers.cloudflare.com/workers-ai/platform/pricing/ before enabling.
3. On the backend host install Ollama, run `ollama pull qwen2.5-coder:1.5b`, then `ollama run qwen2.5-coder:1.5b "Return OK"`. Inspect `ollama ps` for GPU allocation. Set OLLAMA_REPAIR=true and leave LOCAL_REPAIR_GGUF empty. Use a trusted loopback service on port 11434. One repair per worker process may run at a time, with a 4,096-token context, 768 output tokens, 9,000 prompt bytes and at most 25 seconds. A missing service or malformed response triggers a five-minute local cooldown. Valid edits still go through ordinary engineering verification. If local repair cannot supply a patch the configured cloud pool may receive the task.
4. Restart the backend and workers when idle. The live conference launcher rotates the session signing key on restart. Sign in again. From backend run `python -m pytest -q tests/test_capacity_routes.py tests/test_free_routing.py tests/test_provider_recovery.py` for offline verification. Use `python -m app.agents.llm.benchmark` against the same DATABASE_URL as the workers to inspect aggregate performance.

Provider estimates use UTF-8 message size and the capped maximum completion, including failed outbound calls. They cannot measure exact tokenization, external usage, account plan changes or billing. Keep accounts on free plans. Timeouts use the configured first cooldown (default 180 seconds), then at least 900 and 1,800 seconds for repeated timeouts within one hour. A successful tracked task clears the streak. Quota windows and cooldowns survive worker restarts. Never put credentials in a browser bundle, source control or chat.
