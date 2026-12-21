"""End-to-end engineering test: approve → autonomous engineering → COMPLETED.
Runs inline (sync worker, mock LLM) with REAL generated-code test execution."""

from tests.conftest import HOSPITAL_REQUIREMENT, submit_requirement


def _drive_to_approval(client, headers, pid, requirement=HOSPITAL_REQUIREMENT):
    submit_requirement(client, headers, pid, requirement)
    assert client.post(f"/api/projects/{pid}/requirements/analyze", headers=headers).status_code == 202
    assert client.post(f"/api/projects/{pid}/planning", headers=headers).status_code == 202
    assert client.post(f"/api/projects/{pid}/prototype/generate", headers=headers).status_code == 202
    workflow = client.get(f"/api/projects/{pid}/workflow", headers=headers).json()
    assert workflow["status"] == "AWAITING_REVIEW", workflow.get("last_error")
    approval = client.post(f"/api/projects/{pid}/prototype/approve", json={"comment": "ok"}, headers=headers)
    assert approval.status_code == 200, approval.text


def test_engineering_pipeline_to_completed(client, user_headers, project):
    pid = project["id"]
    _drive_to_approval(client, user_headers, pid)

    r = client.post(f"/api/projects/{pid}/engineering/start", headers=user_headers)
    assert r.status_code == 202, r.text

    w = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert w["status"] == "COMPLETED", w.get("last_error")
    assert w["progress"] == 100
    assert w["execution_mode"] == "auto"
    assert [d["engine"] for d in w["harness"]["decisions"][:2]] == ["Native", "Native"]
    assert w["harness"]["tests_passed"] > 0
    assert w["harness"]["record_smoke"].startswith("Create and reopen ")

    # All engineering stages completed
    stages = {s["key"]: s["status"] for s in w["stages"]}
    for key in ("architecture", "database", "backend", "frontend", "integration", "testing", "review", "security", "documentation", "deployment"):
        assert stages[key] == "completed", (key, stages.get(key))

    # Real generated tests executed and passed
    tests = client.get(f"/api/projects/{pid}/testing", headers=user_headers).json()
    assert len(tests) >= 1
    last = tests[-1]
    assert last["status"] == "passed", last["output"][-2000:]
    assert last["passed"] > 0 and last["failed"] == 0

    # Review + security records persisted
    reviews = client.get(f"/api/projects/{pid}/review", headers=user_headers).json()
    assert len(reviews) >= 1 and reviews[-1]["verdict"] in ("approved", "approved_with_notes")
    security = client.get(f"/api/projects/{pid}/security", headers=user_headers).json()
    assert len(security) >= 1 and security[-1]["critical_issues"] == 0

    # Documentation + deployment artifacts exist
    docs = client.get(f"/api/projects/{pid}/documentation", headers=user_headers).json()
    assert any("README" in d["name"] for d in docs)
    deploy = client.get(f"/api/projects/{pid}/deployment", headers=user_headers).json()
    assert any("Dockerfile" in d["path"] for d in deploy)

    # Full-scale React application: sources generated AND actually built with Vite
    from app.services import workspace as ws

    app_root = ws.application_dir(pid)
    assert (app_root / "frontend" / "package.json").exists()
    assert (app_root / "frontend" / "src" / "App.tsx").exists()
    assert (app_root / "frontend" / "src" / "entities.ts").exists()
    dist_index = app_root / "frontend" / "dist" / "index.html"
    assert dist_index.exists(), "Vite production build missing"
    assert "root" in dist_index.read_text(encoding="utf-8")

    token = user_headers["Authorization"].split(" ", 1)[1]
    # Live full-scale application preview serves the built SPA
    r = client.get(f"/api/projects/{pid}/application/preview?token={token}")
    assert r.status_code == 200
    assert "root" in r.text

    # Download center: all packages available with real content
    downloads = client.get(f"/api/projects/{pid}/downloads", headers=user_headers).json()
    assert {d["kind"] for d in downloads} == {"prototype", "application", "docs", "deployment", "full"}
    assert all(d["size"] > 0 for d in downloads)

    r = client.get(f"/api/projects/{pid}/download?type=full&token={token}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    assert len(r.content) > 1000
    import hashlib
    assert hashlib.sha256(r.content).hexdigest() == w["harness"]["packages"]["full"]
    package = ws.artifacts_dir(pid) / "AgentForge_Project.zip"
    package.write_bytes(r.content + b"modified")
    assert client.get(f"/api/projects/{pid}/download?type=full&token={token}").status_code == 409

    # Agent executions recorded across all 14 roles
    agents = client.get(f"/api/projects/{pid}/agents", headers=user_headers).json()
    names = {a["agent"] for a in agents}
    for expected in ("Requirement Analysis Agent", "Planning Agent", "Product/UX & Prototype Agent", "Architecture Agent", "Database Agent", "Backend Agent", "Frontend Agent", "Integration Agent", "Testing Agent", "Review/Critic Agent", "Security/Quality Agent", "Documentation Agent", "Deployment Agent"):
        assert expected in names, expected


def test_generated_backend_actually_runs(client, user_headers, project, monkeypatch):
    """Execute generated auth, CRUD and ownership tests in the offline container."""
    from app.services import workspace
    from app.tools.isolated import run_isolated, source_payload

    pid = project["id"]
    _drive_to_approval(client, user_headers, pid)
    from app.core.config import settings
    monkeypatch.setattr(settings, "opencode_enabled", True)
    assert client.post(f"/api/projects/{pid}/engineering/start", headers=user_headers,
                       json={"execution_mode": "standard"}).status_code == 202
    status = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert status["status"] == "COMPLETED", status["last_error"]
    assert status["execution_mode"] == "standard"
    assert all(d["reason"] == "Standard selected" for d in status["harness"]["decisions"])
    output = run_isolated("tests", source_payload(workspace.application_dir(pid), ("backend", "tests")), 120)
    assert "passed" in output
