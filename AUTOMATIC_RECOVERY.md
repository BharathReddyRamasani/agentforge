# AgentForge automatic recovery plan

Scope covers shared agent execution and generated applications across all projects. Use synthetic inputs for verification.

1. Validate complete candidate edits before writing files. For a single unclosed Python delimiter try one token-aware correction, then compile and run the ordinary safety and duplicate checks. Route ambiguous syntax to bounded regeneration with the compiler location.
2. Pin the schema, API paths, ownership and approval versions in a shared contract. Use it during implementation, integration and debugging. Keep deterministic generators first. Split large journey designs before a timeout.
3. Enforce a native free-request ceiling across model fallbacks and resumed attempts on the same job. Count repair calls separately, retain health and quota checks, and avoid retrying a malformed candidate without feedback.
4. Repair failed integration in the running engineering job. Snapshot source before changes, rebuild affected code, repeat contract checks and roll back rejected patches. Preserve approval and downstream test, review, security and packaging gates.
5. Exercise malformed edits, rollback, quota limits, cancellation, and end-to-end continuation on disposable fixtures. Never claim success when validation is unresolved. Automatic replay after a process crash requires independently verified durable filesystem snapshots and remains separate work.

## Operating policy

Use the deterministic path whenever the approved scope is supported. For other tasks, a fixed primary and backup can both be unavailable. Sending every request to three providers uses scarce quota. AgentForge uses a ranked free pool with sequential fallback. It estimates input size from the UTF-8 prompt, payload and schema. Above approximately 6,000 tokens, journey design, prototype implementation, frontend, backend, test generation and diagnosis use at most two routes per pool invocation. Other calls retain the existing three-attempt ceiling. [Task deadlines](INFERENCE_RELIABILITY.md) apply per pool invocation. Total workflow duration includes all tasks, tests and recovery waits.

Free journey design splits above six criteria or 3,000 characters of criteria when there are at least two criteria. A validated first group survives retry on the same job. A provider timeout pauses the model for 180 seconds by default. Recovery uses the existing three-delay budget and honors Retry-After within the limits in the README.

### Engineering request accounting

Engineering starts with 60 native requests, including 15 marked repairs. Total and repair allowances grow independently in steps of 20 and 5 up to 120 and 30. Each increase requires at least one completed engineering stage since the previous increase for that counter. Repeated debugging attempts, elapsed time and model switches do not qualify. Each allowance increase counts as one extension. The initial grant stays fixed for other job types, capped at 48 total and 10 repairs.

When another owner has work running or queued, or the selected provider has 20 or fewer locally configured daily requests remaining, the increments shrink to 10 and 3. This is a contention safeguard, not a guaranteed per-user quota. Settings are starting values for measurement. Explicit lower ceilings always take precedence.

The provider, model and job counters commit in one database transaction before HTTP dispatch. Local denials roll back all three. Network failures, timeouts and provider rate-limit responses can count. The values measure dispatch reservations, not confirmed provider receipts. OpenCode has separate accounting.

A provider cooldown follows the recovery policy above. An exhausted job allowance cannot replenish by waiting. The diagnostic distinguishes the repair and total limits and indicates whether a hard ceiling or lack of progress prevented extension. Engineering retries can reuse eligible component checkpoints and must repeat validation. No automatic fresh job is created to evade the ceilings.

## Verification and limits

The synthetic tests in backend/tests/test_automatic_repair.py cover local syntax repair, ambiguous source rejection, safety checks, rollback, request limits, long waits, grouped resume and a full engineering run with both a malformed edit and a missing route. A separate isolated run injected an initialization exception into syntactically valid backend code and reached completion after debugging and retesting. The routing tests use simulated HTTP outages. No customer workspace or real provider quota is needed for these checks.

Run from backend with Docker and the sandbox image ready.

```powershell
python -m pytest -q tests/test_automatic_repair.py tests/test_free_routing.py tests/test_guardrails.py tests/test_provider_recovery.py
```

Snapshots protect against rejected changes during a running job. They do not provide transactional crash recovery. A failed validation, exhausted budget, unavailable sandbox or unresolved provider outage can still stop delivery. No per-user scheduling guarantees or live-provider uptime measurements are implied.
