import json
from types import SimpleNamespace

import httpx
import pytest

from app.agents.llm import free, local_repair
from app.agents.llm.base import LLMAuthError, LLMContextLengthError, LLMRateLimitError, LLMRequestError
from app.agents.llm.capacity import reserve_units
from app.agents.llm.factory import get_llm_provider
from app.agents.llm.openai_compat import CloudflareProvider
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.execution import ProviderWindow
from app.schemas.engineering import DebugDiagnosis, SourceEdit


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    for key, value in dict(llm_free_only=True, free_cloudflare=True, cloudflare_account_id="a"*32,
                           cloudflare_api_token="synthetic", free_groq=True, groq_api_key="test",
                           app_env="development", free_timeout_cooldown_seconds=180).items():
        monkeypatch.setattr(settings, key, value)


@pytest.mark.parametrize("role", free.ROLES)
def test_roles(role):
    routes = free.routes(role)
    assert any(name == "cloudflare" for name, _ in routes)
    assert free.GROQ_SMALL in routes and free.GROQ_LARGE in routes


def test_cloudflare(monkeypatch):
    adapter = next(c for c in get_llm_provider("Backend Agent").free_candidates if c.name == "cloudflare")

    def respond(request):
        assert str(request.url) == "https://api.cloudflare.com/client/v4/accounts/" + "a"*32 + "/ai/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer synthetic"
        assert json.loads(request.content)["model"] == free.CF_CODE[1]
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    adapter._transport = httpx.MockTransport(respond)
    assert adapter.complete("test", "sample", max_tokens=512) == "ok"
    with pytest.raises(LLMRequestError):
        free.check_target(*free.CF_CODE, "https://invalid.example", "Bearer synthetic")
    with pytest.raises(LLMAuthError):
        CloudflareProvider("@cf/deepseek-ai/deepseek-v4.1-flash-1017")
    monkeypatch.setattr(settings, "cloudflare_account_id", "../other")
    assert free.CF_CODE not in free.routes("BACKEND_AGENT")
    monkeypatch.setattr(settings, "cloudflare_account_id", "a"*32)
    monkeypatch.setattr(settings, "free_cloudflare", False)
    assert free.CF_CODE not in free.routes("BACKEND_AGENT")


def test_groq_budget_atomic():
    def call(route, size):
        body = {"model": route[1], "messages": [{"content": "x"*size}], "max_tokens": 16384}
        free.reserve(*route, free.endpoint("groq") + "/chat/completions", {"Authorization": "Bearer test"}, body)
        return body["max_tokens"]

    with pytest.raises(LLMContextLengthError):
        call(free.GROQ, 30000)
    assert 1024 < call(free.GROQ, 200) < 7600
    with pytest.raises(LLMRateLimitError) as error:
        call(free.GROQ_SMALL, 100)
    assert 0 < error.value.details["retry_after"] <= 60
    assert error.value.details["attempts"] == 0
    assert free.window("groq")["day"] == 1


def test_neuron_reset():
    with SessionLocal.begin() as db:
        reserve_units(db, "cloudflare", 9000, 86390)
        with pytest.raises(LLMRateLimitError) as error:
            reserve_units(db, "cloudflare", 1, 86395)
        assert error.value.details["retry_after"] == 5
        reserve_units(db, "cloudflare", 1, 86400)


def test_timeout_backoff(monkeypatch):
    monkeypatch.setattr(free, "time", SimpleNamespace(time=lambda: 10000, monotonic=lambda: 10000))
    for delay in (180, 900, 1800):
        free.pause_timeout(*free.GROQ)
        with SessionLocal() as db:
            assert db.get(ProviderWindow, free.model_key(free.GROQ)).blocked_until == 10000 + delay
    free.record_health(SimpleNamespace(name="groq", model=free.GROQ[1]), 1, False, "design_backend")
    with SessionLocal() as db:
        assert not db.get(ProviderWindow, "slow:" + free.model_key(free.GROQ)[6:]).requests


def test_ollama(monkeypatch):
    from app.agents.llm import http
    monkeypatch.setattr(settings, "ollama_repair", True)
    monkeypatch.setattr(settings, "local_repair_gguf", "")
    monkeypatch.setattr(local_repair, "_retry_at", 0)
    path = "backend/main.py"
    payload = {"input": {"source_files": {path: "a = 1"}}}
    diagnosis = DebugDiagnosis(root_cause="wrong value", edits=[SourceEdit(path=path, before="1", after="2")])

    async def post(url, headers, body, timeout, deadline, trust_env):
        assert url == "http://127.0.0.1:11434/api/chat" and not headers and not trust_env
        assert body["format"]["properties"]["edits"]["minItems"] == 1 and timeout <= 25
        assert set(body["format"]["required"]) == {"root_cause", "edits"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"done": True, "message": {"content": diagnosis.model_dump_json()}})

    monkeypatch.setattr(http, "_bounded_post", post)
    assert local_repair.try_repair("fix", payload, DebugDiagnosis)[0] == diagnosis
    diagnosis.edits.clear()
    assert local_repair.try_repair("fix", payload, DebugDiagnosis) is None


def test_zero_cost_skip_replaces_slot(monkeypatch):
    from app.agents.llm.factory import FreePool
    from app.agents.llm.base import LLMAPIError
    calls = []

    def invoke(name):
        calls.append(name)
        if name == "groq":
            raise LLMRateLimitError("reserved", details={"attempts": 0, "local_quota": True})
        if name != "cloudflare":
            raise LLMAPIError("busy")
        return "ok"

    candidates = [SimpleNamespace(name=name, model="test", last_usage={},
                                  complete=lambda *args, n=name: invoke(n))
                  for name in ("groq", "openrouter", "nvidia", "cloudflare")]
    monkeypatch.setattr(free, "rank", lambda candidates, task: candidates)
    pool = FreePool(candidates)
    assert pool.complete("system", "example") == "ok"
    assert calls == ["groq", "openrouter", "nvidia", "cloudflare"]
    assert pool.last_usage["attempt"] == 3


def test_missing_ollama_cools_down(monkeypatch):
    monkeypatch.setattr(settings, "ollama_repair", True)
    monkeypatch.setattr(settings, "local_repair_gguf", "")
    monkeypatch.setattr(local_repair, "_retry_at", 0)
    calls = []

    def missing(*args):
        calls.append(1)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(local_repair, "ollama_response", missing)
    for _ in range(2):
        assert local_repair.try_repair("fix", {"input": {"source_files": {"backend/main.py": "x"}}},
                                       DebugDiagnosis) is None
    assert len(calls) == 1
