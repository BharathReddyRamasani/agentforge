# AgentForge workflow and performance audit

16 December 2026 · Local engineering assessment

## What was examined

The static scan found 1,046 function definitions and callbacks across 131 files with functions. These include 542 backend entries, 467 frontend entries, 22 Docker entries and 15 script entries.

Run `python scripts/audit_functions.py` from the repository root after installing the frontend dependencies. The generated `docs/function-inventory.csv` lists Python function definitions under backend/app, docker and scripts, and TypeScript or JavaScript functions and callbacks under the active frontend source directories and Docker workers. It records file, line, length, branch sites including nested code, selected review hints and Python route decorators. The scope excludes dependencies, framework output, generated customer projects, test code, migrations, shell scripts and inline template strings. The inventory measures static structure. A listed function may still have untested branches.

The review followed request handling from the Next.js UI through FastAPI, SQLAlchemy, the queue, agent orchestration, generated application checks and downloads. Browser runs used isolated accounts, mock inference, SQLite and fake Redis. Separate tests exercised PostgreSQL, the OpenCode worker and the generated application in a browser. Existing local projects were not resubmitted.

## Defects and changes

| Area | Problem or trigger | Change and verification |
| --- | --- | --- |
| Dashboard | Loading 500 descriptions plus per-project activity caused up to 17 calls. Older reviews and totals could be missed. | One owner-scoped overview endpoint. Grouped counts, seven recent projects, five review links with access to the rest, eight events, four tasks and four artifacts. The 507-project test checks isolation and a seven-read SQL budget including authentication. |
| Projects | Search, status counts and client pagination stopped at the latest 500 records. Late responses could overwrite a newer query. | Apply escaped name search, group filtering and deterministic ordering before SQL pagination. Abort obsolete requests, debounce text entry and clamp pages after deletion. |
| Downloads | Up to 500 simultaneous package requests after fetching a project list. Missing files produced blank cards. | Fetch 20 completed projects per page using one request. Read file sizes without creating directories. Distinguish missing packages from storage errors and retain healthy results. |
| Project creation | A project could persist before its workflow row existed. An oversized brief could fail at the second request. | Project, workflow and creation audit commit together. Name and brief lengths are checked before submission. Server-side validation also limits the initial description. |
| Local storage | SQLite could reuse deleted IDs while an old workspace or vector namespace still existed. | SQLite reserves an unused directory during creation. New SQLite project tables also use AUTOINCREMENT. Existing retained files are left untouched. |
| Navigation | Initial stream polling duplicated the page load, and old project data could appear during navigation. | Reset the active project and invalidate stale responses. Start the stream at the last event already loaded. Stop at idle terminal states. |
| Planning | Idle states could appear as active prototype builds, with a misleading resume button. | Only infer a running stage when a job owns it. Show the analysis or plan until the next user action. Check the selected tab and absence of Resume Workflow in the browser. |
| Workflow order | Early planning or generation could be queued without required inputs. An earlier stage could supersede a failed, approved build. | Return 409 for missing prerequisites. Direct early-stage requests cannot bypass pending revisions or an existing approval. |
| Feedback | Retrying a failed plan revision could skip the requested change or recreate its feedback row. | Reuse the saved feedback ID and version. Save the revised plan and addressed marker together. A repeated interruption test verifies one feedback record. |
| Worker continuity | SQLite skipped running rows after a process died. One failed dispatch could block subsequent jobs. | Acquire the project lock before recovering abandoned work. Mark unfinished tasks and stages failed and require an explicit retry. Isolate dispatch exceptions by lease and check shutdown between leases. |
| Cancellation and retry | Cancellation failed for queued analysis before the status advanced. A concurrent action could clear stale markers on a different job. | Cancel only the matching lease. Clear stale stage markers, errors and timestamps in the retry claim. |
| Event streams | A connection could remain checked out while the client waited. Historical events could cause redundant refreshes. | Release the authentication session and read each event batch in a short-lived session. Sleep asynchronously, drain replay batches, coalesce updates and pause hidden-page polling. Connection release and Last-Event-ID are regression tested. |
| AI providers | Bare transient custom-provider failures stopped on the first call. Routes could underreport the number of attempts. | Apply bounded backoff only where no transport or pool owns the retry. Record cumulative attempts across free routes. Verify counts against observed calls. Authentication errors stop immediately. |
| CI | A frontend build alone did not exercise user workflows. | Add Chromium installation and the isolated production UI workflow to the engineering job. Hosted execution is pending. |

## Measured performance

The benchmark used 50 synthetic completed projects, 2,000-character descriptions and 12 events, tasks and artifacts per project. No ZIP files were placed on disk. The old request pattern used existing individual routes. The revised pattern used the aggregate routes. Each entry reports the median of three serial TestClient runs and uncompressed response body bytes.

| View | Requests before → after | Bytes before → after | Median serial time before → after |
| --- | --- | --- | --- |
| Overview | 17 → 1 | 135,569 → 3,810 | 539.4 → 51.2 ms |
| Downloads, all 50 projects | 51 → 3 | 111,653 → 3,647 | 1,466.3 → 156.8 ms |

The first downloads page requires one call. The old browser issued many requests concurrently. These timings measure cumulative serial work on this machine. Production latency, throughput under contention, real package storage and browser paint times still require measurement.

## Verification record

The initial suite ran with Docker integration enabled. It reported 198 passed, one failure and three live-provider skips. The failed test exposed the custom provider retry issue. After the fix, the 88-test provider and workspace selection passed, including the original failure. Three explicit call-count checks passed separately.

The production build and Edge workflow passed. The browser checked registration, sign-in, mobile navigation, search, oversized input, project creation, review, revision requests, stale-version rejection, approval, engineering, evidence tabs, the generated app preview, package listing and ZIP download. The final run recorded zero HTTP and console errors. It recorded request cancellations during navigation, filter changes and downloads. The test independently confirmed the downloaded archive and the preview. An earlier run also reported a network suspension warning that did not recur on the last run.

The workflow selection reported 44 passes and a single storage failure before the final directory reservation change. The storage regression initially demonstrated that advancing an inserted SQLite ID alone could still allow reuse after the next deletion. The final reservation change passed the 18-test storage, project and runtime suite. A separate 14-test selection passed the generated application browser checks, PostgreSQL lock recovery, event replay and prototype loop. Test selections overlap and must not be added together as a unique test count. The initial broad run predates the fixes. The later checks targeted the changed behavior.

## Local recovery

The local API had one outstanding engineering lease from December 4. The worker reacquired its project lock, marked the abandoned job interrupted and released the workflow. No active lease remained. The project can be explicitly retried. Existing files were retained and no project was rebuilt automatically.

## Remaining risks and priorities

1. **Before public rollout.** Rotate credentials previously shared in chat. Replace long-lived token query parameters for event streams, previews and downloads with scoped authentication. Validate revocation, preview isolation, log redaction and credential expiry in staging.
2. **Provider capacity.** The production free-only model list shares a single OpenRouter account. A provider outage or exhausted account can still stop all choices. Verify quotas and failure behavior with a controlled production-like workload. Free-tier continuity has no guarantee.
3. **Durability.** Exercise real Redis failover and multi-worker contention in staging. File and vector namespaces need a documented retention and deletion policy. Existing retained directories are preserved. Check for pre-existing overlap before migrating data.
4. **Large projects.** History endpoints still fetch entire agent and test histories. Active pages can request four resources per refresh. Add cursor pagination, log-size limits and incremental state updates after profiling representative project sizes.
5. **Maintainability.** Prioritize smaller components for PrototypeView and ProjectPage, and split WorkflowRunner._run_engineering by stage. Preserve version approval, cancellation and partial-output tests during any refactor.
6. **Verification limits.** The three opt-in live inference tests, hosted CI, real-device accessibility, concurrent production load, and public deployment were outside the local run. Browser automation verifies a representative workflow. It cannot establish that every generated application or every function behaves correctly.

## Reproduction

From the repository root, run `python scripts/audit_functions.py` with frontend dependencies installed. Run `python scripts/benchmark_workspace.py` for the isolated benchmark. It checks the resolved SQLite and workspace paths before seeding synthetic records and disposes the connection pool before cleanup.

From backend, run `python -m pytest -q tests/test_workspace_audit.py`. For the larger engineering suite, prepare the Docker images in the engineering workflow and set `VERIFY_OPENCODE=1`. Leave live provider opt-ins unset for mock inference. From frontend, run `npm run build` with `NEXT_PUBLIC_API_URL=http://localhost:8000` and then `python verification/workflow.py`. Set `FRONTEND_TEST_BROWSER=msedge` if using installed Edge instead of Playwright Chromium.
