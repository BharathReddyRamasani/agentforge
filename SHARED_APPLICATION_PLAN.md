# Shared application specification and incremental engineering

1. Derive a versioned control and entry contract from approved journeys, including reload steps, session, seed prerequisites, screen, route, choices and persistence. Pin the requirements, plan and prototype versions. Preserve acceptance steps verbatim. Reject divergent specifications.
2. Use one control definition for the preview and production React generation. Keep live handlers, protected routes, real API calls and server authorization separate from simulation. Compile supported operations locally. Require an implementation for every other behavior.
3. Before building, check static targets and types. Bind a missing test identifier only to one compatible, unambiguous existing element. Leave dynamic controls to runtime verification. Never manufacture expected values or rewrite a failed test.
4. Save reusable stage results scoped to the project, engine mode and approved inputs. Revalidate restored data and source. Always rerun build, integration, generated tests, browser journeys and release checks. Keep previous source during candidate evaluation and roll back rejected changes.
5. Use isolated sessions and approved same-origin paths. Allow one clean replay for transient timeouts. Diagnose failures using actual route and visible controls. Limit targeted browser fixes to two plus one component replacement. Reject repeated or empty changes. Keep free-provider quota and cancellation gates.
6. Validate with isolated synthetic projects, malformed contracts, changed inputs, mixed sessions, persistence, regressions and outages. Measure additional model calls and completion time before widening deterministic coverage.

## Implementation boundaries

The preview stores a versioned interaction contract. Engineering verifies it against the approved journeys and plan, then adds resources, API ownership, architecture and expected outcomes to the generated application's docs/application-spec.json. Each entry points to ordered acceptance steps in the same file. The original journeys remain in docs/acceptance.json. Older approvals default to the root route and the original session semantics.

The control compiler emits HTML and React starter elements from the same definition. Self-contained numeric operations on the authenticated dashboard can be mounted locally when the entire widget is absent. Existing record and lending compilers retain their own templates. Custom components, simulated service replacement, special permissions and business logic still require engineering. Free-text prerequisites guide generation. They are not executable instructions. Browser tests use a fresh identity or an anonymous context and verify declared durable writes through a fresh browser context.

Static preflight handles simple JSX. A matching id or name can supply a missing test identifier when the match is unique and the element type is compatible. Runtime verification is authoritative for dynamic controls and nested navigation. The validator never chooses a different session to make an assertion succeed. A conflicting approval may need a new prototype revision.

Native stage designs up to 512,000 serialized characters are retained in the failed job. Only the most recent previous engineering job for the same project qualifies. Design fingerprints include approved versions, execution mode, provider, schema, inputs and generator seed. Files are rematerialized and verified. Completed jobs clear their own cache. OpenCode assignments and local compilers run afresh. The retry mechanism does not recover an arbitrary in-flight process after a crash.

## Reproduction

Build the version 4 sandbox from the repository root. Existing installations with an explicit SANDBOX_IMAGE override must update it as well. Restart the backend and workers after updating the image.

~~~powershell
docker build -t agentforge-runtime:5 docker/sandbox
Set-Location backend
python -m pytest -q tests/test_shared_ui.py tests/test_hybrid_pipeline.py tests/test_automatic_repair.py tests/test_local_records.py tests/test_lending_preview.py tests/test_release_contracts.py
~~~

Use simulated providers for fault injection. Measure actual completion rate, per-stage latency, retries and provider reservations separately under representative concurrent loads before setting production service targets.
