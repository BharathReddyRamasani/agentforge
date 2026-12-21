"""Project CRUD and notifications."""


def test_project_crud(client, user_headers):
    r = client.post("/api/projects", json={"name": "P1", "description": "desc"}, headers=user_headers)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["status"] == "CREATED"

    r = client.get("/api/projects", headers=user_headers)
    assert r.json()["total"] >= 1

    r = client.get(f"/api/projects/{pid}", headers=user_headers)
    assert r.status_code == 200

    r = client.get(f"/api/projects/{pid}/workflow", headers=user_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "CREATED"
    assert len(r.json()["stages"]) == 13

    assert client.delete(f"/api/projects/{pid}", headers=user_headers).status_code == 204
    assert client.get(f"/api/projects/{pid}", headers=user_headers).status_code == 404


def test_notifications_flow(client, user_headers, project):
    from tests.conftest import submit_requirement

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    client.post(f"/api/projects/{pid}/planning", headers=user_headers)
    client.post(f"/api/projects/{pid}/prototype/generate", headers=user_headers)

    r = client.get("/api/notifications", headers=user_headers)
    assert r.status_code == 200
    assert any("review" in n["title"].lower() or "prototype" in n["title"].lower() for n in r.json())

    nid = r.json()[0]["id"]
    assert client.post(f"/api/notifications/{nid}/read", headers=user_headers).status_code == 200
    r = client.get("/api/notifications?unread_only=true", headers=user_headers)
    assert all(n["id"] != nid for n in r.json())


def test_audit_trail_survives_project_delete(client, user_headers, project):
    """Deleting a project must preserve history: earlier audit rows are detached
    (not cascade-destroyed) and the deletion itself is recorded."""
    from tests.conftest import submit_requirement

    from app.core.database import SessionLocal
    from app.models.events import AuditLog

    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    db = SessionLocal()
    try:
        before = db.query(AuditLog).filter(AuditLog.project_id == pid).count()
        assert before >= 2
    finally:
        db.close()
    assert client.delete(f"/api/projects/{pid}", headers=user_headers).status_code == 204
    db = SessionLocal()
    try:
        detached = db.query(AuditLog).filter(AuditLog.project_id.is_(None)).all()
        actions = [a.action for a in detached]
        assert "project_deleted" in actions
        assert "requirement_submitted" in actions
        assert "project_created" in actions
        assert db.query(AuditLog).filter(AuditLog.project_id == pid).count() == 0
    finally:
        db.close()


def test_owner_numbers_and_removal(client, user_headers):
    from tests.conftest import auth_headers_for
    from app.core.config import settings
    from pathlib import Path

    def create(headers):
        return client.post("/api/projects", headers=headers, json={"name": "New"}).raise_for_status().json()
    other = auth_headers_for(client, "second-number@example.com")
    first, second, independent = create(user_headers), create(user_headers), create(other)
    assert [p["project_number"] for p in (first, second, independent)] == [1, 2, 1]
    work = Path(settings.workspace_dir) / str(first["id"])
    index = Path(settings.rag_dir) / f"project_{first['id']}.json"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text("[]")
    (work / "sample.txt").write_text("Private")
    for item in (first, second):
        assert client.delete(f"/api/projects/{item['id']}", headers=user_headers).status_code == 204
    assert not work.exists() and not index.exists()
    fresh = create(user_headers)
    assert fresh["project_number"] == 1 and fresh["id"] > independent["id"]
    assert create(other)["project_number"] == 2


def test_generated_unique_keys_are_owner_scoped():
    from app.services.codegen.database_sql import generate_models_py, generate_schema_sql
    entities = [{"name": "Parcel", "fields": [("code", "string")], "unique_keys": ["code"]}]
    assert "owner_id, func.lower(func.trim(code))" in generate_models_py(entities, "Dispatch")
    assert "(owner_id, lower(trim(code)))" in generate_schema_sql(entities, "Dispatch")
