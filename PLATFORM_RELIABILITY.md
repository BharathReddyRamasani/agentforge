# AgentForge platform reliability plan

## Decision

Use the hybrid compiler with Native generation and a bounded pool of eligible free routes. The unit of routing is one task. Users can submit requirements without checking or selecting a model. Keep the approval boundary between the prototype and engineering.

| Option | Best use | Trade-off |
| --- | --- | --- |
| One primary and a fixed backup | Small installations with predictable requests | Both routes may share a quota or fail on the same large input. |
| Health-ranked free pool | Varied reasoning and code tasks | Every operation still consumes provider capacity if implemented only through inference. |
| **Hybrid compiler and health-ranked pool** | **Recommended for AgentForge** | Reusable operations remove calls. New business rules still require implementation and verification. |

A 4 GB GPU is unnecessary for this path. Remote model timeouts and account quotas are independent of local graphics memory. No new local model server, downloads or paid routes are required.

## Execution policy

1. Parse only supported record contracts locally. Accept explicit add, edit, delete and search requests when fully covered. Preserve any unmatched requirements for AI-assisted analysis. The local-only path supports private records with two to six named text fields, with the first field unique per owner.
2. Reuse local plans, prototype shells and validated action bindings. The prototype runtime now also handles minimum, maximum and range on finite numeric inputs. New preview operations do not imply a complete offline backend for arbitrary applications.
3. Use Native for free-pool Auto engineering. Keep the generated scaffolds, static source checks, isolated builds, backend tests, approved browser journeys, review and packaging gates. Target debugging at files named by diagnostics and direct local imports. Retain the wider source when the log gives no location. A repair with no changed files stops before another identical build. The initial frontend loop has three builds total.
4. Interleave queued work by owner in each database discovery pass. Keep project locks and database-backed provider and model reservations. One worker is appropriate for a shared demo pool. Long active tasks are non-preemptive, so this ordering alone cannot guarantee equal throughput.
5. Keep authorization failures terminal. For transient failures, check shared account windows, model windows and the process circuit together. If every route is blocked, report the earliest time any route can satisfy all three restrictions, with zero outbound attempts.

## Free-tier settings

| Control | Recommended starting policy |
| --- | --- |
| Model selection | Rank by task, quota usage, and recent latency and failures. Prefer independent accounts after task-specific ordering. Defer Groq for large payloads. Reserve at most one SandBase route when enabled. |
| Health | Worker-local penalty with a five-minute half-life. No prompts, credentials or project IDs in the score. Shared database windows remain authoritative. |
| Attempt budget | Three total attempts per pool call, corrections included. No nested transport retries. |
| Time | 35 seconds for analysis, 45 for small preview tasks, typically 60–90 for other structured work. Selected source and prototype tasks above 24,000 rendered characters can use up to 120 seconds. |
| Pool deadline | Effective maximum 270 seconds per call, including when an older environment specifies 540. A smaller configured pool or request timeout still applies. Remaining time is divided across remaining routes. Three routes initially receive at most 90 seconds each. |
| Cooldowns | Default model timeout pause 180 seconds. HTTP 429 waits at least 60 seconds and 503 at least 30. Honor longer provider reset signals. Repeated malformed output is deprioritized for that task for 180 seconds. |
| Recovery | Default job budget of three delayed recoveries with 30, 60 and 120 second bases plus up to 25% jitter. A wait over 300 seconds ends automatic recovery. One pool-timeout recovery per unchanged checkpoint or engineering task, within the shared ceiling. |
| Quota | Keep LLM_FREE_ONLY enabled. Set local daily and minute ceilings within the actual account allowances. Local counters cannot establish the vendor's remaining quota. |

OpenRouter requests use allowlisted free variants and zero price ceilings. Direct provider keys should belong to dedicated unbilled accounts. AgentForge cannot inspect external billing status. Development-only routes are unavailable in production. No live provider requests were used in this verification.

## Release checks

Run from the backend directory with Docker Desktop running and the sandbox image installed.

~~~powershell
python -m pytest -q tests/test_platform_resilience.py tests/test_free_routing.py tests/test_llm_providers.py tests/test_source_edits.py tests/test_output_recovery.py tests/test_opencode.py tests/test_harness.py tests/test_runtime_integrity.py tests/test_release_contracts.py
python -m pytest -q tests/test_local_records.py tests/test_engineering.py tests/test_provider_recovery.py tests/test_hybrid_preview.py tests/test_hybrid_pipeline.py --durations=10
~~~

For a demonstration use the local launcher from the repository root with the production frontend build. The local path delivers supported applications without model calls. Rehearsal mode simulates model answers and should be labelled as such. Live mode requires working free accounts. Restart any existing workers before relying on the new behavior.

~~~powershell
python scripts/conference.py --mode local
~~~

## Remaining work before broad release

- Measure live completion rates, provider-specific throttling, time per stage and repair counts over multiple synthetic domains and concurrent owners. Record median and 95th percentile times. Current tests do not predict a live error count.
- Add per-owner token allowances and a shared admission policy for multiple workers. The existing limits count requests and use reported token resets. Payload character count is a heuristic.
- Add versioned engineering workspace snapshots and idempotent stage replay before allowing automatic recovery after a worker crash. Current engineering retries run in the same worker. Preserve partial work on interruption.
- Expand end-to-end compiler contracts only alongside backend isolation, validation, browser and package tests. Keep custom permissions and external integrations behind explicit checks.

## Verification results

| Check | Result |
| --- | --- |
| Routing, resilience, source edits, runtime and release contracts | 149 passed |
| Local delivery, engineering and provider recovery | 31 passed |
| Hybrid prototype and application pipeline | 13 passed |
| Next.js production build and disposable browser workflow | Passed through ZIP download, with no console or HTTP errors reported |
| Local demo launcher prerequisite check | Passed |

The 193 tests above exclude repeat runs. A separate timing run repeated 19 checks successfully. Two offline deliveries took 39.27 and 39.54 seconds, including automated approval and ZIP checks. A hybrid pipeline with simulated model responses took 40.75 seconds. These measurements exclude human review and live inference. To estimate a live run, add queue time, total model latency, retry waits and extra builds to the local work. For example, 20 sequential calls averaging 15 seconds add five minutes before any repairs. The 270-second limit applies separately to each pool call.

The UI test recorded aborted network requests during navigation and download, but reached the final success assertion. Python emitted a Requests dependency compatibility warning and a Starlette test client deprecation warning. Review dependency pins before distribution.
