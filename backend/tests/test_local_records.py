"""Model-independent tracker delivery using real browser and application checks."""
import io
import zipfile
import pytest
from app.services.codegen.records import parse
from tests.conftest import submit_requirement


@pytest.mark.parametrize("brief", [
    "Create a plant catalog with fields name, species and location.",
    "Build a parcel tracker with fields code, destination, status",
    "Make a supplier directory with fields company, contact_name",
    "Track experiments with fields sample_code, result",
    "Build a CRUD app for orders with fields reference, address",
])
def test_compilation(brief):
    spec = parse(brief)
    assert spec and spec.design().journeys[0].persists_record
    assert spec.revise("Add field notes").fields[-1] == "notes"
    assert spec.revise("Add SSO and billing") is None
    assert spec.revise("Add field " + spec.fields[0]) is None
    assert not parse(brief + " and send notifications on change")
    assert not parse(brief + ". Enable manager approval.")


@pytest.mark.parametrize("brief", [
    "Make a shared parcel tracker with fields name, status",
    "Create a plant catalog with fields name, name",
    "Create a plant catalog with fields name, password",
    "Make a record tracker with fields code, cost: decimal",
])
def test_custom_work_is_not_silently_downgraded(brief):
    assert parse(brief) is None


@pytest.mark.parametrize("brief, local_only", [
    ("Build a parcel tracker with fields code, destination, status", False),
    ("Create a botanical catalog with fields species, habitat, bloom_month, region, climate", True),
])
def test_offline_delivery(client, user_headers, project, monkeypatch, brief, local_only):
    from app.agents import base
    from app.core.config import settings
    monkeypatch.setattr(settings, "llm_local_only", local_only)
    monkeypatch.setattr(settings, "llm_free_only", True)
    def unavailable(*args, **kwargs):
        raise AssertionError("Local delivery requested a provider for " + str(kwargs))
    monkeypatch.setattr(base, "get_llm_provider", unavailable)
    pid = project["id"]
    url = f"/api/projects/{pid}"
    submit_requirement(client, user_headers, pid, brief)

    def run(path, body=None):
        response = client.post(url + "/" + path, headers=user_headers, json=body or {})
        assert response.is_success, response.text[:400]
        state = client.get(url + "/workflow", headers=user_headers).json()
        print(path, state["status"], flush=True)
        assert state["status"] != "FAILED", state.get("last_error")
        return state

    run("requirements/analyze")
    run("planning")
    assert run("prototype/generate")["status"] == "AWAITING_REVIEW"
    if local_only:
        blocked = client.post(url + "/prototype/feedback", headers=user_headers, json={"feedback": "Add custom analytics"})
        assert blocked.status_code == 422
    assert run("prototype/feedback", {"feedback": "Add field notes"})["status"] == "AWAITING_REVIEW"
    run("prototype/approve", {"prototype_version": 2})
    assert run("engineering/start", {"execution_mode": "standard" if local_only else "auto"})["status"] == "COMPLETED"
    evidence = client.get(url + "/evidence", headers=user_headers).raise_for_status().json()
    assert evidence["latest_engineering"]["journeys_passed"] > 0
    assert {entry["provider"] for entry in evidence["agent_history"]} == {"local"}
    blob = client.get(url + "/download?type=application", headers=user_headers).raise_for_status().content
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        assert archive.testzip() is None
        assert b"attr_notes" in archive.read("application/backend/models.py")
        assert archive.read("application/frontend/dist/index.html")



def test_local_only_mode_and_preflight(client, user_headers, monkeypatch):
    from app.agents.llm.factory import get_llm_provider
    from app.agents.llm.base import LLMError
    from app.core.config import settings
    monkeypatch.setattr(settings, "llm_local_only", True)
    with pytest.raises(LLMError, match="Local-only"):
        get_llm_provider("Planning Agent")
    for brief, expected in [("Build a private asset register with fields tag, location", True),
                            ("Build a register with payments and recurring subscriptions", False)]:
        result = client.post("/api/projects/capabilities", headers=user_headers, json={"description": brief})
        assert result.json()["local"] == expected
        assert result.json()["local_only"]
    assert client.get("/api/projects", headers=user_headers).json()["total"] == 0


def test_altered_source_cannot_pass_local_review():
    spec = parse("Build a ticket tracker with fields code, owner_name")
    with pytest.raises(ValueError, match="Unexpected executable"):
        spec.verify("security_audit", {"source_files": {"backend/main.py": "pass"}})
