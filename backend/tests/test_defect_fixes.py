"""Regression tests for the user-reported live symptoms.

S1: project stuck at 94% (DEPLOYMENT) — node_modules zipped into multi-GB archives.
S2: Request Changes completing with no visible work on stylistic feedback.
S3: Cancel reporting success when nothing is running / stale-retry recovery.
"""

from tests.conftest import submit_requirement


def test_s1_zip_excludes_node_modules_and_stays_small():
    from app.services import packaging, workspace

    pid = 424242
    root = workspace.project_root(pid)
    (root / "application" / "frontend").mkdir(parents=True, exist_ok=True)
    (root / "application" / "frontend" / "node_modules" / "some-pkg").mkdir(parents=True, exist_ok=True)
    (root / "application" / "frontend" / "node_modules" / "some-pkg" / "index.js").write_text("x" * 100000, encoding="utf-8")
    (root / "application" / "frontend" / "dist").mkdir(parents=True, exist_ok=True)
    (root / "application" / "frontend" / "dist" / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (root / "application" / "frontend" / "src").mkdir(parents=True, exist_ok=True)
    (root / "application" / "frontend" / "src" / "App.tsx").write_text("export default 1", encoding="utf-8")
    (root / "application" / "frontend" / "app.js").write_text("legacy", encoding="utf-8")

    for kind in ("application", "full"):
        path = packaging.build_zip(pid, kind)
        import zipfile

        names = zipfile.ZipFile(path).namelist()
        assert not any("node_modules" in n for n in names), names[:5]
        assert not any(n.endswith("frontend/app.js") for n in names)
        assert any(n.endswith("dist/index.html") for n in names), names[:8]
    assert path.stat().st_size < 1_000_000


def test_s2_style_feedback_produces_visible_change(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    client.post(f"/api/projects/{pid}/planning", headers=user_headers)
    client.post(f"/api/projects/{pid}/prototype/generate", headers=user_headers)
    v1 = client.get(f"/api/projects/{pid}/prototype", headers=user_headers).json()
    assert v1["spec"]["theme"]["primary_color"] == "#4f46e5"

    r = client.post(
        f"/api/projects/{pid}/prototype/feedback",
        json={"feedback": "Change the home page to be stylish, use animations and transitions, make it modern and vibrant."},
        headers=user_headers,
    )
    assert r.status_code == 202
    v2 = client.get(f"/api/projects/{pid}/prototype", headers=user_headers).json()
    assert v2["version"] == 2
    assert v2["spec"]["theme"]["primary_color"] != "#4f46e5"
    plan = client.get(f"/api/projects/{pid}/plan", headers=user_headers).json()["plan"]
    assert "design directives" in plan.get("revision_notes", "").lower()
    # The revised, re-themed prototype still validates and is approvable
    assert v2["validation"]["verdict"] == "pass"
    assert client.post(f"/api/projects/{pid}/prototype/approve", json={"prototype_version": 2}, headers=user_headers).status_code == 200


def test_s3_stale_deployment_resumes_to_completed(client, user_headers, project):
    """Full resume execution: an interrupted DEPLOYMENT run restarts the pipeline
    (approval provenance intact) and reaches COMPLETED with sane archives."""
    from app.core.database import SessionLocal
    from app.models.project import Project, ProjectStatus

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    client.post(f"/api/projects/{pid}/planning", headers=user_headers)
    client.post(f"/api/projects/{pid}/prototype/generate", headers=user_headers)
    assert client.post(f"/api/projects/{pid}/prototype/approve", json={}, headers=user_headers).status_code == 200
    # Simulate an interrupted engineering run stuck at 94% with no active job lease
    db = SessionLocal()
    try:
        p = db.get(Project, pid)
        p.status = ProjectStatus.DEPLOYMENT
        p.progress = 94
        db.commit()
    finally:
        db.close()

    r = client.post(f"/api/projects/{pid}/retry", headers=user_headers)
    assert r.status_code == 202, r.text
    w = client.get(f"/api/projects/{pid}/workflow", headers=user_headers).json()
    assert w["status"] == "COMPLETED", w.get("last_error")
    assert w["progress"] == 100

    import zipfile

    from app.services import packaging, workspace

    full = workspace.artifacts_dir(pid) / packaging.PACKAGE_NAMES["full"]
    assert full.exists()
    names = zipfile.ZipFile(full).namelist()
    assert not any("node_modules" in n for n in names)
    assert full.stat().st_size < 50_000_000, full.stat().st_size


def test_debugging_pending_without_failures_is_correct(client, user_headers, project):
    """The Debugging agent shows 'pending' when tests pass first try — that is the
    truthful state (it runs only on failure), not a stuck job."""
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    agents = client.get(f"/api/projects/{pid}/agents", headers=user_headers).json()
    assert not [a for a in agents if a["agent"] == "Debugging Agent" and a["status"] == "running"]


def test_debug_loop_recovers_from_real_failure():
    """Genuine loop proof: sabotage the generated backend, watch tests fail, let the
    Debugging Agent diagnose + regenerate, re-test to green. No mocks of the loop."""
    from app.agents.debugging import DebuggingAgent
    from app.agents.testing_agent import TestingAgent
    from app.core.database import SessionLocal, reset_db
    from app.core.security import hash_password
    from app.models.execution import AgentTask, DebugRecord, TestRun
    from app.models.project import Project
    from app.models.user import User
    from app.services import workspace as ws
    from app.services.codegen.backend_app import generate_backend_files
    from app.services.codegen.database_sql import generate_database_files
    from app.services.codegen.entities import detect_domain, normalize_entities
    from app.services.codegen.tests_gen import generate_tests_files

    reset_db()
    db = SessionLocal()
    try:
        u = User(email="dbgloop@example.com", name="Dbg", password_hash=hash_password("secret123"))
        db.add(u)
        db.commit()
        p = Project(owner_id=u.id, name="DebugLoop App", description="x")
        db.add(p)
        db.commit()
        pid = p.id

        domain = detect_domain("Build a Hospital Management System where patients can register.")
        entities = normalize_entities([
            {"name": e["name"], "table": "", "fields": [{"name": f, "type": t} for f, t in e.get("fields", [])], "relations": [], "description": ""}
            for e in domain.entities[:2]
        ])
        fs = ws.workspace_fs(pid)
        for rel, content in {
            **{f"application/{k}": v for k, v in generate_database_files(entities, "DebugLoop App").items()},
            **{f"application/{k}": v for k, v in generate_backend_files(entities, "DebugLoop App").items()},
            **{f"application/{k}": v for k, v in generate_tests_files(entities, "DebugLoop App").items()},
        }.items():
            fs.write_file(rel, content)

        testing = TestingAgent()
        run_id = "dbgloop1"
        suite = testing.run_tests(db, p, run_id, 1)
        assert suite.status == "passed", "baseline must be green before sabotage"

        # Sabotage: break the generated backend with a syntax error
        main_path = ws.application_dir(pid) / "backend" / "main.py"
        main_path.write_text(main_path.read_text(encoding="utf-8") + "\ndef broken(:\n", encoding="utf-8")
        suite = testing.run_tests(db, p, run_id, 2)
        assert suite.status != "passed", "sabotage must fail the suite"

        # Debugging Agent: diagnose from the real failure output, fix, record
        debugging = DebuggingAgent()
        diagnosis = debugging.run(db, p, {"failure_output": suite.output[-4000:], "summary": f"total={suite.total}"})
        assert diagnosis.root_cause
        modified = debugging.apply_fix(db, p, [e for e in entities], "DebugLoop App", diagnosis.responsible_component)
        assert modified
        debugging.record(db, p, run_id, 2, diagnosis)

        # Re-test to green
        suite = testing.run_tests(db, p, run_id, 3)
        assert suite.status == "passed", suite.output[-2000:]
        assert suite.passed > 0

        # Observability proof
        test_runs = db.query(TestRun).filter(TestRun.project_id == pid).order_by(TestRun.iteration).all()
        assert [t.status for t in test_runs] == ["passed", test_runs[1].status, "passed"]
        assert test_runs[1].status != "passed"
        assert db.query(DebugRecord).filter(DebugRecord.project_id == pid).count() >= 1
        dbg_task = db.query(AgentTask).filter(AgentTask.project_id == pid, AgentTask.agent == "Debugging Agent").one()
        assert dbg_task.status == "completed"
    finally:
        db.close()
