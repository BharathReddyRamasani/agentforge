# Generated application account and release checks

## Failure model

A generated resource form can displace account creation. Calling an owner-scoped API from that form then fails because the visitor has no application session. A browser test that inserts an API token before visiting the form can miss this defect. A changed JWT signing key or an expired session can also lead to a 401.

## Implementation

1. The generated entry point owns account routing before business routes render. Reserve /login and /register for user accounts. Public business entry paths come from explicitly anonymous approved journeys. All other paths require a verified session. The backend still enforces access and ownership.
2. Keep session state and the API client in shared generated modules. Reject edits that replace these modules or remove the account handlers. Keep business registration in separate resource pages. Send protected requests through apiFetch.
3. On a protected 401, clear only the matching session and notify the router. This works inside the memory-based preview and the standalone browser. Never automatically repeat a write. Login failures stay on the login page. Network failures do not erase credentials.
4. Build with TypeScript and Vite. In an isolated browser, exercise account creation without a preset token, check identity, invalidate the session and sign in again. Check unauthenticated entry to protected journey paths. Keep existing approved journeys and persistence checks. An account request cannot satisfy a business write.
5. Check the application ZIP and full ZIP against hashes of the browser-tested frontend bundle and backend Python files before marking delivery complete. ZIP verification checks file parity. It cannot certify every end-user OS or locally changed dependency.

## Rollout

Build agentforge-runtime:5 following the README. Update any SANDBOX_IMAGE override and restart workers and API together. Older validators cannot provide the required evidence. This change applies to future generations. It does not rewrite previous projects or archives.

Run from backend with Docker, Chrome and Playwright installed in the test environment.

```powershell
$env:AF_BROWSER_TEST='1'
python -m pytest -q tests/test_account_contract.py tests/test_preview_continuity.py tests/test_shared_ui.py tests/test_engineering.py::test_engineering_pipeline_to_completed
```
