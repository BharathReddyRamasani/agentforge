"""Release evidence and the isolated results viewer."""
import pytest
from starlette.websockets import WebSocketDisconnect

from app.services.application_preview import normalize_request, preview_page


def test_bridge_accepts_only_app_api_messages():
    msg = dict(id=4, method="GET", path="/api/books", headers={"cookie": "no", "authorization": "app"})
    assert normalize_request(msg)["headers"] == {"authorization": "app"}
    for change in [dict(path="https://example.com"), dict(path="/admin"), dict(method="CONNECT"),
                   dict(body="***"), dict(headers={"authorization": "invalid\nvalue"})]:
        with pytest.raises(ValueError):
            normalize_request({**msg, **change})


def test_viewer_does_not_execute_index_at_platform_origin(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/main.js").write_text("console.log('sandbox code')")
    (tmp_path / "index.html").write_text(
        '<script>alert("index")</script><script src="./assets/main.js"></script>')
    host = preview_page(tmp_path)
    assert 'sandbox="allow-scripts allow-forms"' in host
    assert 'alert("index")' not in host and "sandbox code" not in host
    assert "allow-same-origin" not in host


def test_preview_rejects_untrusted_origin_or_missing_session(client, project):
    for origin in ["https://example.org", "http://testserver"]:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/projects/{project['id']}/application/session",
                                          headers={"origin": origin}):
                pytest.fail("unexpected preview access")


def test_evidence_owner_only_and_no_prompt_leak(client, project, user_headers):
    from tests.conftest import auth_headers_for, submit_requirement

    pid = project["id"]
    submit_requirement(client, user_headers, pid, "Build an inventory tracker with a private research brief.")
    client.post(f"/api/projects/{pid}/requirements/analyze", headers=user_headers)
    url = f"/api/projects/{pid}/evidence"
    report = client.get(url, headers=user_headers)
    assert report.status_code == 200
    assert report.json()["agent_history"][0]["provider"] == "mock"
    assert "private research brief" not in report.text
    assert "input_payload" not in report.text
    assert client.get(url, headers=auth_headers_for(client, "another@example.org")).status_code == 403
    assert client.get(url).status_code == 401

def test_failed_evidence_has_route_and_code_without_raw_error(client, project, user_headers, monkeypatch):
    from app.agents.llm.base import LLMTimeoutError
    from app.agents.llm.mock import MockLLMProvider
    from tests.conftest import submit_requirement

    def timeout(*args, **kwargs):
        raise LLMTimeoutError("private response fragment", provider="sample", model="trial", details={"attempts": 2})
    monkeypatch.setattr(MockLLMProvider, "complete_json", timeout)
    pid = project["id"]
    submit_requirement(client, user_headers, pid)
    base = f"/api/projects/{pid}"
    client.post(base + "/requirements/analyze", headers=user_headers)
    report = client.get(base + "/evidence", headers=user_headers)
    call = report.json()["agent_history"][-1]
    assert (call["provider"], call["model"], call["error_code"]) == ("sample", "trial", "LLM_TIMEOUT")
    assert "private response fragment" not in report.text
