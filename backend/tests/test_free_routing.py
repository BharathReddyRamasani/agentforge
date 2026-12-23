from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from app.agents.llm.base import LLMAuthError, LLMRateLimitError, LLMRequestError
from app.agents.llm.factory import get_llm_provider
from app.agents.llm.free import (FLINT, LIGHTNING, NIM, MINIMAX, QWEN, ULTRA, check_target, observe,
                                 rank, routes, sdk_provider, window)
from app.agents.llm.resilience import circuits
from app.core.config import settings
from app.services.opencode.runtime import ExecutionError


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(settings, "llm_free_only", True)
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "free_nvidia_build", True)
    monkeypatch.setattr(settings, "free_sandbase", False)
    monkeypatch.setattr(settings, "free_groq", False)
    monkeypatch.setattr(settings, "free_gemini", False)
    monkeypatch.setattr(settings, "nvidia_api_key", "nim-test")
    monkeypatch.setattr(settings, "openrouter_api_key", "router-test")
    monkeypatch.setattr(settings, "llm_max_retries", 0)
    monkeypatch.setattr(settings, "opencode_models", {"/".join(t): (131072, 4096)
                                                     for t in (FLINT, LIGHTNING, NIM)})


def test_roles_skip_unapproved_credentials_and_overrides(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_BACKEND_AGENT", "openai")
    monkeypatch.setenv("LLM_MODEL_BACKEND_AGENT", "paid")
    assert routes("ARCHITECTURE_AGENT")[0] == ULTRA
    assert routes("PRODUCT_UX_PROTOTYPE_AGENT")[0] == MINIMAX
    assert routes("DOCUMENTATION_AGENT")[0] == LIGHTNING
    for role in ("Planning Agent", "Documentation Agent", "Frontend Agent", "Backend Agent"):
        first, second, *_ = rank(get_llm_provider(role).free_candidates)
        assert first.name != second.name
        assert first.model.removesuffix(":free") != second.model.removesuffix(":free")
    assert get_llm_provider("Backend Agent").primary.model == FLINT[1]
    monkeypatch.setattr(settings, "app_env", "production")
    assert NIM not in routes("PLANNING_AGENT")
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    with pytest.raises(LLMAuthError):
        get_llm_provider("Backend Agent")


def test_forbid_paid_or_redirected_models():
    url = "https://openrouter.ai/api/v1/chat/completions"
    check_target(*FLINT, url, "Bearer router-test")
    with pytest.raises(LLMRequestError):
        check_target("openrouter", FLINT[1].split(":")[0], url, "Bearer router-test")
    with pytest.raises(LLMRequestError):
        check_target(*FLINT, url + ".invalid", "Bearer router-test")
    with pytest.raises(LLMAuthError):
        check_target(*FLINT, url, "Bearer nim-test")


def test_quota_atomic_across_workers(monkeypatch):
    monkeypatch.setattr(settings, "free_router_rpm", 3)
    monkeypatch.setattr(settings, "free_router_daily", 5)

    def claim(_):
        try:
            window("openrouter", consume=True)
            return True
        except LLMRateLimitError:
            return False

    with ThreadPoolExecutor(5) as executor:
        assert sum(executor.map(claim, range(12))) == 3
    assert window("nvidia")["day"] == 0


def test_shared_daily_limit_and_session_pinning(monkeypatch):
    monkeypatch.setattr(settings, "free_router_daily", 1)
    provider = get_llm_provider("Backend Agent")
    assert sdk_provider(provider).model == FLINT[1]
    window("openrouter", consume=True)
    assert sdk_provider(provider).name == "nvidia"
    monkeypatch.setattr(settings, "free_nvidia_build", False)
    with pytest.raises(ExecutionError, match="no_available"):
        sdk_provider(provider)


def test_confirmed_account_exhaustion_blocks_all_models_until_reset(monkeypatch):
    import time
    now = time.time()
    assert observe("openrouter", {"x-ratelimit-remaining": "0",
                                  "x-ratelimit-reset": str(int((now + 600) * 1000))}) > 0
    with pytest.raises(LLMRateLimitError):
        window("openrouter", consume=True)
    assert rank(get_llm_provider("Backend Agent").free_candidates)[0].name == "nvidia"
    assert sdk_provider(get_llm_provider("Backend Agent")).name == "nvidia"
    monkeypatch.setattr(time, "time", lambda: now + 601)
    assert window("openrouter")["day"] == 0


def test_free_json_request_and_transient_fallback(monkeypatch):
    import json
    provider = get_llm_provider("Backend Agent")
    seen = []

    def respond(request):
        data = json.loads(request.content)
        seen.append(data["model"])
        if data["model"] == FLINT[1]:
            assert "reasoning" not in data
            assert data["provider"]["max_price"]["prompt"] == 0
            return httpx.Response(503)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    for candidate in provider.free_candidates:
        candidate._transport = httpx.MockTransport(respond)
    assert provider.complete("system", "payload") == "ok"
    assert seen == [FLINT[1], QWEN[1]]
    assert provider.last_usage["attempt"] == len(seen)
    assert not circuits.available(provider.primary)
    assert sdk_provider(provider).name == "nvidia"
    assert window("nvidia")["day"] == window("openrouter")["day"] == 1


def test_per_model_limit_rolls_back_shared_slot(monkeypatch):
    monkeypatch.setattr(settings, "free_model_rpm", 1)
    pool = get_llm_provider("Backend Agent")
    window("openrouter", consume=True, model=FLINT[1])
    with pytest.raises(LLMRateLimitError):
        window("openrouter", consume=True, model=FLINT[1])
    assert window("openrouter")["minute"] == 1
    assert rank(pool.free_candidates)[0].model == QWEN[1]
    window("openrouter", consume=True, model=LIGHTNING[1])
    assert window("openrouter")["minute"] == 2


def test_healthy_models_share_load():
    pool = get_llm_provider("Frontend Agent")
    chosen = []
    for _ in range(5):
        model = rank(pool.free_candidates)[0]
        chosen.append(model.model)
        window(model.name, model=model.model, consume=True)
    assert len(set(chosen)) >= 3


def test_pool_stops_after_three_or_auth_failure(monkeypatch):
    from app.agents.llm.base import LLMAPIError
    for code, expected, count in [(503, LLMAPIError, 3), (401, LLMAuthError, 1)]:
        circuits.states.clear()
        pool = get_llm_provider("Backend Agent")
        seen = []

        def respond(request):
            seen.append(request.url.host)
            return httpx.Response(code)

        for model in pool.free_candidates:
            model._transport = httpx.MockTransport(respond)
        with pytest.raises(expected) as failure:
            pool.complete("system", "task")
        assert len(seen) == count == failure.value.details["attempts"]


@pytest.mark.parametrize("calls,error,allowed", [
    (1, "rate_limited", True), (1, "provider_unavailable", True),
    (2, "rate_limited", False), (1, "provider_stream_interrupted", False),
    (1, "provider_timeout", False), (1, "provider_auth", False)])
def test_sdk_backup_only_before_first_response(monkeypatch, calls, error, allowed):
    import asyncio
    from app.services.opencode import runtime
    provider = sdk_provider(get_llm_provider("Backend Agent"))
    seen = []

    async def relay(client, model, body, send, report):
        seen.append(model.name)
        if model is provider:
            raise ExecutionError(error)

    monkeypatch.setattr(runtime, "relay", relay)
    run = runtime.relay_with_backup(None, provider, {}, None, lambda *a, **k: None,
                                    {"context": 131072, "output": 4096}, calls)
    if allowed:
        assert asyncio.run(run).name == "nvidia"
        assert seen == ["openrouter", "nvidia"]
    else:
        with pytest.raises(ExecutionError, match=error):
            asyncio.run(run)
        assert len(seen) == 1


def test_prototype_timeout_rotates_models_across_workers(monkeypatch):
    import json
    from app.agents.llm.base import LLMTimeoutError
    from app.schemas.prototype import JourneyDesign

    monkeypatch.setattr(settings, "llm_timeout", 120)
    monkeypatch.setattr(settings, "provider_cooldown_seconds", 1)
    calls = []
    def respond(request):
        model = json.loads(request.content)["model"]
        calls.append(model)
        assert request.extensions["timeout"]["read"] <= 45
        assert request.extensions["timeout"]["connect"] <= 10
        if len(calls) == 2:
            return httpx.Response(404, json={"error": "model not found"})
        if len(calls) <= 3:
            raise httpx.ReadTimeout("slow")
        content = {"journeys": [{"name": "Save", "criteria": [1], "steps": [
            {"action": "click", "target": "save"}, {"action": "expect", "target": "status", "value": "Saved"}]}]}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})

    def generate():
        pool = get_llm_provider("Product/UX & Prototype Agent")
        for adapter in pool.free_candidates:
            adapter._transport = httpx.MockTransport(respond)
        return pool.complete_json("system", {}, JourneyDesign, "design_prototype_journeys")

    with pytest.raises(LLMTimeoutError) as failure:
        generate()
    assert failure.value.details["pool_timeout"] and failure.value.details["attempts"] == 3
    assert calls[0] == LIGHTNING[1] and len(set(calls)) == 3
    assert "LLM_MODEL_NOT_FOUND" in str(failure.value)
    assert not any("muse-ember" in target for _, target in routes("PRODUCT_UX_PROTOTYPE_AGENT"))
    circuits.states.clear()  # Simulate a different worker claiming the same job.
    result, usage = generate()
    assert result.journeys[0].name == "Save" and usage["attempt"] == 1
    assert calls[-1] not in calls[:3]


def test_request_budget_does_not_restart_on_fallback(monkeypatch):
    from app.agents.llm.http import pool_deadline
    from app.agents.llm.base import LLMTimeoutError
    import time

    pool = get_llm_provider("Backend Agent")
    seen = []
    def respond(request):
        seen.append(request.extensions["timeout"]["read"])
        pool_deadline.set(time.monotonic() - 1)
        return httpx.Response(503)

    for adapter in pool.free_candidates:
        adapter._transport = httpx.MockTransport(respond)
    with pytest.raises(LLMTimeoutError) as failure:
        pool.complete("system", "task")
    assert failure.value.details["attempts"] == len(seen) == 1
    assert pool_deadline.get() is None


def test_custom_script_uses_three_distinct_routes(monkeypatch):
    import json
    from app.agents.prototype import PreviewBehavior

    calls = []
    monkeypatch.setattr(settings, "llm_max_retries", 2)

    def respond(request):
        calls.append(json.loads(request.content)["model"])
        assert request.extensions["timeout"]["read"] <= 45
        if len(calls) == 2:
            raise httpx.ReadTimeout("slow")
        content = {} if len(calls) == 1 else {"javascript": "preview.render([]);"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]})

    pool = get_llm_provider("Product/UX & Prototype Agent")
    for adapter in pool.free_candidates:
        adapter._transport = httpx.MockTransport(respond)
    script, usage = pool.complete_json("system", {"input": {"requested_component": "javascript"}},
                                       PreviewBehavior, "implement_working_prototype")
    assert script.javascript == "preview.render([]);"
    assert len(set(calls)) == usage["attempt"] == 3

def test_degraded_nvidia_deployment_fails_over_and_pauses_only_that_model():
    import json
    pool = get_llm_provider("Requirement Analysis Agent")
    seen = []

    def respond(request):
        model = json.loads(request.content)["model"]
        seen.append(model)
        if model == ULTRA[1]:
            return httpx.Response(400, json={"status": 400, "title": "Bad Request",
                "detail": "Function id '12345-abc': DEGRADED function cannot be invoked"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    for candidate in pool.free_candidates:
        candidate._transport = httpx.MockTransport(respond)
    assert pool.complete("system", "request") == "ok"
    assert len(seen) == 2 and seen[0] == ULTRA[1]
    assert pool.last_usage["fallback_reason"] == "LLM_MODEL_UNAVAILABLE"
    remaining = [c.model for c in rank(get_llm_provider("Planning Agent").free_candidates)]
    assert ULTRA[1] not in remaining and QWEN[1] in remaining


@pytest.mark.parametrize("provider,detail", [
    ("openrouter", "DEGRADED function cannot be invoked"),
    ("nvidia", "invalid messages: DEGRADED function cannot be invoked"),
    ("nvidia", "invalid temperature"),
])
def test_unrelated_bad_request_stays_terminal(provider, detail):
    import json
    from app.agents.llm.base import normalize_http_error
    error = normalize_http_error(400, json.dumps({"detail": detail}), provider=provider, model="test")
    assert isinstance(error, LLMRequestError) and not error.retryable


def test_openrouter_wrapped_nvidia_degradation(monkeypatch):
    import json
    from app.agents.llm.base import LLMModelUnavailableError, normalize_http_error
    from app.agents.llm.free import OR_ULTRA, pause_degraded_deployment
    raw = json.dumps({"detail": "Function id 'abcdef-987': DEGRADED function cannot be invoked"})
    body = json.dumps({"error": {"code": 400, "metadata": {"raw": raw, "provider_name": "Nvidia"}}})
    error = normalize_http_error(400, body, provider="openrouter", model=OR_ULTRA[1])
    assert isinstance(error, LLMModelUnavailableError) and error.retryable
    assert "abcdef" not in str(error) and "body" not in error.details
    pause_degraded_deployment(*OR_ULTRA)
    pool = get_llm_provider("Requirement Analysis Agent")
    remaining = [c.model for c in rank(pool.free_candidates)]
    assert not {OR_ULTRA[1], ULTRA[1]}.intersection(remaining)
    assert QWEN[1] in remaining


@pytest.mark.parametrize("role,primary,backup", [
    ("Requirement Analysis Agent", "gemini", "groq"),
    ("Debugging Agent", "groq", "gemini"),
])
def test_confirmed_free_accounts_fail_over_across_protocols(monkeypatch, role, primary, backup):
    from pydantic import BaseModel
    from app.agents.llm.free import GEMINI, GROQ
    class Verdict(BaseModel):
        ok: bool

    for name in ("groq", "gemini"):
        monkeypatch.setattr(settings, f"free_{name}", True)
        monkeypatch.setattr(settings, f"{name}_api_key", name + "-test")
    pool = get_llm_provider(role)
    assert len({c.name for c in rank(pool.free_candidates)[:3]}) == 3
    seen = []

    def respond(request):
        google = request.url.host == "generativelanguage.googleapis.com"
        seen.append("gemini" if google else "groq")
        if google:
            assert request.headers["x-goog-api-key"] == "gemini-test"
            assert request.url.path == f"/v1beta/models/{GEMINI[1]}:generateContent"
            assert "authorization" not in request.headers
        else:
            assert request.url.host == "api.groq.com"
            assert request.headers["authorization"] == "Bearer groq-test"
            assert "x-goog-api-key" not in request.headers
        if len(seen) == 1:
            return httpx.Response(503)
        answer = '{"ok": true}'
        if google:
            return httpx.Response(200, json={"candidates":[{"content":{"parts":[{"text":answer}]}}]})
        return httpx.Response(200, json={"choices":[{"message":{"content":answer}}]})

    for candidate in pool.free_candidates:
        candidate._transport = httpx.MockTransport(respond)
    result, usage = pool.complete_json("system", {}, Verdict, "analyze_requirement")
    assert result.ok and seen == [primary, backup]
    assert usage["fallback_from"] == primary and usage["provider"] == backup
    assert usage["attempt"] == 2
    remaining = {(c.name, c.model) for c in rank(pool.free_candidates)}
    assert (GEMINI if primary == "gemini" else GROQ) not in remaining
    if primary == "gemini":
        from app.agents.llm.free import GEMINI_ALT
        assert GEMINI_ALT in remaining
    with pytest.raises(LLMRequestError):
        check_target(*GEMINI, "https://example.invalid", "gemini-test")
    monkeypatch.setattr(settings, "app_env", "production")
    assert not set(routes("PLANNING_AGENT")).intersection({GEMINI, GROQ})


def test_groq_oversized_prompt_can_move_to_another_model():
    from app.agents.llm.base import LLMContextLengthError, normalize_http_error
    error = normalize_http_error(413, "Request too large for model", provider="groq", model="qwen")
    assert isinstance(error, LLMContextLengthError)
    assert isinstance(normalize_http_error(413, "unknown", provider="groq", model="qwen"), LLMRequestError)


@pytest.mark.parametrize("status,provider", [(429, "groq"), (503, "gemini")])
def test_shared_pause_after_transient_response(monkeypatch, status, provider):
    from app.agents.llm.free import GROQ, GEMINI
    for name in ("groq", "gemini"):
        monkeypatch.setattr(settings, f"free_{name}", True)
        monkeypatch.setattr(settings, f"{name}_api_key", name + "-test")
    role = "Debugging Agent" if provider == "groq" else "Planning Agent"
    pool = get_llm_provider(role)
    def respond(request):
        google = request.url.host == "generativelanguage.googleapis.com"
        if google == (provider == "gemini"):
            return httpx.Response(status, headers={"Retry-After": "90"})
        if google:
            return httpx.Response(200, json={"candidates":[{"content":{"parts":[{"text":"ok"}]}}]})
        return httpx.Response(200, json={"choices":[{"message":{"content":"ok"}}]})
    for c in pool.free_candidates:
        c._transport = httpx.MockTransport(respond)
    assert pool.complete("system", "payload") == "ok"
    assert pool.last_usage["fallback_from"] == provider
    circuits.states.clear()
    remaining = {(c.name, c.model) for c in rank(get_llm_provider(role).free_candidates)}
    assert (GROQ if provider == "groq" else GEMINI) not in remaining


@pytest.mark.parametrize("outage", [False, True])
def test_sandbase_reserved_for_second_fallback(monkeypatch, outage):
    import json
    from app.agents.llm.free import SANDBASE
    from app.agents.llm.http import pool_slots
    monkeypatch.setattr(settings, "free_sandbase", True)
    monkeypatch.setattr(settings, "sandbase_api_key", "sandbase-test")
    monkeypatch.setattr(settings, "llm_timeout", 120)
    monkeypatch.setattr(settings, "free_pool_budget_seconds", 150)
    pool = get_llm_provider("Planning Agent")
    seen = []

    def respond(request):
        model = json.loads(request.content)["model"]
        seen.append(model)
        if len(seen) == 1:
            assert request.extensions["timeout"]["read"] <= 50
        if model in [t[1] for t in SANDBASE]:
            assert request.url == "https://api.sandbase.ai/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer sandbase-test"
            assert model.endswith(":free")
        elif outage:
            return httpx.Response(503)
        return httpx.Response(200, json={"choices": [{"message":{"content":"yes"}}]})

    for adapter in pool.free_candidates:
        adapter._transport = httpx.MockTransport(respond)
    assert pool.complete("system", "payload") == "yes"
    assert pool_slots.get() == 1
    assert len(seen) == (3 if outage else 1)
    assert (pool.last_usage["provider"] == "sandbase") == outage
    assert window("sandbase")["day"] == int(outage)
    if outage:
        assert seen[-1] == SANDBASE[0][1]


def test_sandbase_uses_one_eligible_alias_and_never_paid(monkeypatch):
    from app.agents.llm.free import SANDBASE, pause_model
    from app.agents.llm.openai_compat import SandBaseProvider
    monkeypatch.setattr(settings, "free_sandbase", True)
    monkeypatch.setattr(settings, "sandbase_api_key", "sandbase-test")
    url = "https://api.sandbase.ai/v1/chat/completions"
    paid = SANDBASE[0][1].removesuffix(":free")
    with pytest.raises(ValueError):
        SandBaseProvider(model=paid)
    with pytest.raises(LLMRequestError):
        check_target("sandbase", paid, url, "Bearer sandbase-test")
    with pytest.raises(LLMRequestError):
        check_target(*SANDBASE[0], url + ".invalid", "Bearer sandbase-test")
    pause_model(*SANDBASE[0], 120)
    pool = get_llm_provider("Backend Agent")
    assert [c.model for c in rank(pool.free_candidates) if c.name == "sandbase"] == [SANDBASE[1][1]]
    monkeypatch.setattr(settings, "free_sandbase_daily", 1)
    window("sandbase", consume=True)
    assert all(c.name != "sandbase" for c in rank(pool.free_candidates))


def test_token_reset_and_task_specific_backoff(monkeypatch):
    from app.agents.llm.free import observe, window, avoid_invalid_outputs, record_invalid_output
    from app.agents.llm.base import LLMRateLimitError
    assert observe("groq", {"x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "1m2.4s"}) == 63
    with pytest.raises(LLMRateLimitError):
        window("groq")
    candidates = get_llm_provider("Planning Agent").free_candidates
    first = candidates[0]
    record_invalid_output(first, "plan_application")
    assert avoid_invalid_outputs(candidates, "plan_application")[0] is not first
    assert avoid_invalid_outputs(candidates, "analyze_requirement")[0] is first


def test_large_journey_outage_spends_only_two_attempts():
    from app.agents.llm.base import LLMTimeoutError
    from app.schemas.prototype import JourneyDesign

    calls = []
    def respond(request):
        calls.append(request.url.host)
        raise httpx.ReadTimeout("slow")

    pool = get_llm_provider("Product/UX & Prototype Agent")
    for adapter in pool.free_candidates:
        adapter._transport = httpx.MockTransport(respond)
    with pytest.raises(LLMTimeoutError) as failure:
        pool.complete_json("system", {"input": {"brief": "x" * 30000}}, JourneyDesign, "design_prototype_journeys")
    assert failure.value.details["attempts"] == len(calls) == 2
