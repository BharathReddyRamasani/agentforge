"""Production hardening: error envelope, request IDs, logout revocation, pagination."""

from tests.conftest import submit_requirement


def test_ready_alias(client):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["ready"] is True


def test_error_envelope_shape(client):
    r = client.get("/api/projects/999999", headers={"Authorization": "Bearer invalid"})
    assert r.status_code == 401
    body = r.json()
    assert "error" in body
    assert body["error"]["code"] == "UNAUTHENTICATED"
    assert body["error"]["request_id"]
    assert "message" in body["error"]


def test_not_found_envelope_and_request_id_header(client, user_headers):
    r = client.get("/api/projects/999999", headers=user_headers)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "NOT_FOUND"
    assert r.headers.get("X-Request-ID") == r.json()["error"]["request_id"]


def test_validation_envelope(client):
    r = client.post("/api/auth/register", json={"email": "not-an-email", "name": "x", "password": "short"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_logout_revokes_token(client, user_headers):
    assert client.get("/api/auth/me", headers=user_headers).status_code == 200
    r = client.post("/api/auth/logout", headers=user_headers)
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=user_headers).status_code == 401
    assert client.get("/api/projects", headers=user_headers).status_code == 401


def test_same_second_logins_have_independent_revocation(monkeypatch):
    from datetime import datetime, timezone
    from app.core import security, token_blacklist

    instant = datetime.now(timezone.utc)

    class FixedClock:
        @staticmethod
        def now(tz):
            return instant

    monkeypatch.setattr(security, "datetime", FixedClock)
    first, second = (security.create_access_token("1") for _ in range(2))
    assert token_blacklist.revoke_token(first)
    assert token_blacklist.is_revoked(first)
    assert not token_blacklist.is_revoked(second)
    assert security.decode_access_token(second) == "1"


def test_rate_limit_still_applies_within_one_test(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from fastapi import HTTPException
    from app.api import deps

    monkeypatch.setattr(deps, "time", SimpleNamespace(monotonic=lambda: 1000))
    request = SimpleNamespace(client=SimpleNamespace(host="testclient"))
    for _ in range(deps.RATE_LIMIT):
        deps.check_rate_limit(request)
    with pytest.raises(HTTPException) as exc:
        deps.check_rate_limit(request)
    assert exc.value.status_code == 429


def test_planning_get_endpoint(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    assert client.get(f"/api/projects/{pid}/planning", headers=user_headers).status_code == 404
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    client.post(f"/api/projects/{pid}/planning", headers=user_headers)
    for path in (f"/api/projects/{pid}/planning", f"/api/projects/{pid}/plan"):
        r = client.get(path, headers=user_headers)
        assert r.status_code == 200, path
        assert r.json()["version"] == 1


def test_project_list_pagination(client, user_headers):
    for i in range(3):
        created = client.post("/api/projects", json={"name": f"P{i}", "description": "d"}, headers=user_headers)
        assert created.status_code == 201, created.text
    first = client.get("/api/projects?limit=2&offset=0", headers=user_headers)
    assert first.status_code == 200, first.text
    r = first.json()
    assert r["total"] >= 3 and len(r["items"]) == 2
    second = client.get("/api/projects?limit=2&offset=2", headers=user_headers)
    assert second.status_code == 200, second.text
    r2 = second.json()
    assert r2["total"] == r["total"]
    first_page = set(p["id"] for p in r["items"])
    second_page = set(p["id"] for p in r2["items"])
    assert first_page.isdisjoint(second_page)
