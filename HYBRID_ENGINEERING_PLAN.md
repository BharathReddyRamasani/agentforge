# AgentForge hybrid engineering plan

## Objective

Deliver useful applications even when all model requests fail. Keep the existing free provider pool for interpretation and custom code. Select capabilities from the requirements and approved interactions, independently of user IDs, project names and industry.

## First release

1. Recognize a complete, bounded requirement before constructing a provider. Start with private record trackers with two to six text fields. The first field identifies a record per account. Show assumptions in the plan. Reject partial matches, unsupported rules and unsafe names. Route those briefs through the existing custom workflow.
2. Generate traced analysis, a plan and browser journeys from one immutable specification. Compile create, list, search, update, delete and reload checks. Use the existing isolated preview runtime. Support adding fields through feedback, preserving prior revisions.
3. Bind local engineering to the exact approved plan and journeys in Auto and Standard. Keep Advanced explicit. Generate React, FastAPI, SQLAlchemy, tests, documentation and packaging from maintained templates.
4. Run real integration, build, account isolation, API, browser, persistence, review and security checks. Local reviews report only what they verify. Reject missing evidence or unexpected source changes. Preserve user approval and prevent release on failure.
5. Reduce provider use elsewhere. Reuse validated local operations and plans when the contract matches. Rank free routes by health, quota and request size. Checkpoint work, retry within bounds and expose waits. Never replace unsupported custom behavior with demo data.
6. Verify with fresh users, unrelated field sets, unsupported briefs and a test that makes provider access fail. Exercise a revision, explicit approval, engineering, ZIP download and integrity checks. Run regression tests for existing AI-assisted flows and build the UI.

## Using the local path

Enter “Build a parcel tracker with fields code, destination, status” or “Create a plant catalog with fields name, species, location”. Use “Add field notes” in feedback. All fields are required text. Search matches any field. Review the plan and prototype before approving Auto or Standard engineering. Docker and the AgentForge runtime image are required for execution checks.

## Implementation and rollout

- The New Project screen offers **Local tracker** and **Check this brief**. The authenticated capability check runs the same parser as the workflow and saves no draft. Users can continue with ordinary free-form requirements in hybrid mode.
- Trackers, catalogs, registers and directories accept two to six distinct text field names. Start each name with a letter and use letters, digits or underscores. The compiler also recognizes forms such as “Track experiments with fields sample_code, result”. Unknown rules, incomplete contracts, sensitive field names and unmatched clauses go to the custom path. Do not use this path to store credentials.
- Auto and Standard check the stored requirement, analysis, revision chain, plan and approved browser journeys before selecting local engineering. Local builds use template comparison, actual CRUD and authentication tests, a static scan, compilation and browser verification. These checks do not constitute a full security audit. Keep the delivery blocked if a check fails.
- The free-model pool shares a time budget across remaining attempts. A malformed response lowers the priority of that model for the affected task for three minutes. Groq exhaustion headers with supported reset durations pause new requests across workers. These controls complement the existing bounded retries and saved prototype checkpoints.
- Keep the default live launcher for hybrid use. For a disconnected model demonstration, stop the live launcher first and run `python scripts/conference.py --mode local --build` from the repository root. This uses separate local accounts and storage. Install dependencies and build the Docker sandbox image beforehand. The mode disables external model creation and OpenCode. To return to live use `python scripts/conference.py --mode live` after stopping the local launcher.
- On a configured backend, `LLM_LOCAL_ONLY=true` requires `OPENCODE_ENABLED=false` and `EMBEDDING_PROVIDER=tfidf`. Apply identical settings to API and workers. Local-only mode rejects unsupported operations. To roll back the implementation, drain active jobs and keep the source and database snapshots together. Previously saved approvals still require verification.

## Verification

Run `python -m pytest -q tests/test_local_records.py` from the backend with the sandbox available. Provider construction is blocked in the two end-to-end cases. Each case builds a prototype, adds a field via feedback, approves v2, executes engineering, checks that every agent execution reports local provenance and reads the downloaded ZIP. The tests use temporary databases and workspaces.

For the hybrid path run the free routing, harness, release contract, recovery and hybrid preview suites. Run `python frontend/verification/workflow.py` from the repository root against a production frontend build. This browser test uses a temporary backend and simulated custom inference, exercises both capability responses and validates the downloadable application.

## Further coverage and operational targets

- Extend the specification with typed fields, relationships, permissions, transitions, calculations, scheduling and external integrations only when each has matching prototype and application checks.
- Measure generation latency, valid responses per provider and task, token use, retry delay and completion rate by capability. Compare against the same brief suite before changing defaults.
- Add distributed tenant-aware scheduling and resumable engineering checkpoints with immutable build manifests before operating a shared public service. Respect provider quotas, avoid automatic paid routes and retain user cancellation.
- Require zero model calls on the supported path, zero releases with failed mandatory checks and no claims of offline coverage for unrecognized requirements. Live custom tasks can still wait for providers.
