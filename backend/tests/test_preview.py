"""Preview serving: index gates by token, sub-assets authenticate via the short-lived
HttpOnly preview cookie (relative asset URLs drop query strings), expired sessions
get a friendly HTML page instead of a blank iframe."""

from tests.conftest import submit_requirement


def _scaffold_dist(pid: int):
    from app.services import workspace as ws

    dist = ws.application_dir(pid) / "frontend" / "dist"
    (dist / "assets").mkdir(parents=True, exist_ok=True)
    (dist / "index.html").write_text(
        '<html><head><script src="./assets/app.js"></script></head><body><div id="root"></div></body></html>',
        encoding="utf-8",
    )
    (dist / "assets" / "app.js").write_text("console.log('app')", encoding="utf-8")
    return dist


def test_preview_cookie_authenticates_sub_assets(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    _scaffold_dist(pid)
    token = user_headers["Authorization"].split(" ", 1)[1]

    # index with token -> 200 and sets the HttpOnly preview cookie
    r = client.get(f"/api/projects/{pid}/application/preview/?token={token}")
    assert r.status_code == 200, r.text
    assert "agentforge_preview" in r.headers.get("set-cookie", "")

    # sub-asset WITHOUT token (browser drops query strings on relative URLs) -> 200 via cookie
    client.cookies.clear()
    assert client.get(f"/api/projects/{pid}/application/preview/assets/app.js").status_code == 401
    r = client.get(f"/api/projects/{pid}/application/preview/?token={token}")
    assert r.status_code == 200
    r = client.get(f"/api/projects/{pid}/application/preview/assets/app.js")
    assert r.status_code == 200, r.text
    assert "console.log" in r.text

    # path traversal blocked
    assert client.get(f"/api/projects/{pid}/application/preview/?token={token}").status_code == 200
    r = client.get(f"/api/projects/{pid}/application/preview/..%2F..%2Frequirements.json?token={token}")
    assert r.status_code in (401, 403, 404)


def test_preview_expired_session_shows_friendly_page(client, user_headers, project):
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    _scaffold_dist(pid)
    r = client.get(f"/api/projects/{pid}/application/preview/?token=expired.invalid.token")
    assert r.status_code == 401
    assert "Session expired" in r.text
    r = client.get(f"/api/projects/{pid}/prototype/preview?token=expired.invalid.token")
    # no prototype built yet -> 404 takes precedence only after auth; auth fails first
    assert r.status_code in (401, 404)
