"""Explicit zero-price routes. Reserve each outbound attempt, including SDK retries."""
import hashlib
import math
import re
import time
import threading

from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.exc import SQLAlchemyError

from app.agents.llm.base import LLMAuthError, LLMRateLimitError, LLMRequestError
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.execution import ProviderWindow

LIGHTNING = ("openrouter", "nvidia/nemotron-3.5-lightning:free")
FLINT = ("openrouter", "recursive/flint-v1.1:free")
NIM = ("nvidia", "nvidia/nemotron-3.5-lightning-30b-a3b")
QWEN = ("nvidia", "qwen/qwen4-35b-a3b")
MINIMAX = ("nvidia", "minimaxai/minimax-m3.1-flash")
ULTRA = ("nvidia", "nvidia/nemotron-3-ultra-550b-a55b")
SUPER = ("nvidia", "nvidia/nemotron-3.5-super-vl-120b-a12b")
OR_ULTRA = ("openrouter", ULTRA[1] + ":free")
OR_SUPER = ("openrouter", "nvidia/nemotron-3.5-super-vl:free")
GROQ = ("groq", "qwen/qwen3.8-27b")
GEMINI = ("gemini", "gemini-3.5-flash-lite")
GEMINI_ALT = ("gemini", "gemini-3.1-flash-lite")
SANDBASE = (("sandbase", "deepseek/deepseek-v4.1-flash:free"),
            ("sandbase", "deepseek/deepseek-v4.1-flash-1214:free"))
ENDPOINTS = {"sandbase": "https://api.sandbase.ai/v1", "groq": "https://api.groq.com/openai/v1", "gemini": "https://generativelanguage.googleapis.com",
             "openrouter": "https://openrouter.ai/api/v1", "nvidia": "https://integrate.api.nvidia.com/v1"}
PROFILES = {
    "reason": (GEMINI, GROQ, ULTRA, GEMINI_ALT, QWEN, OR_ULTRA, NIM, LIGHTNING, FLINT),
    "review": (GEMINI, QWEN, GROQ, GEMINI_ALT, OR_ULTRA, ULTRA, FLINT, NIM, LIGHTNING),
    "design": (GEMINI, MINIMAX, GROQ, GEMINI_ALT, LIGHTNING, FLINT, QWEN, OR_SUPER, NIM, SUPER),
    "code": (FLINT, GEMINI, GROQ, GEMINI_ALT, QWEN, MINIMAX, NIM, LIGHTNING),
    "repair": (GROQ, GEMINI, QWEN, GEMINI_ALT, FLINT, MINIMAX, LIGHTNING, NIM),
    "routine": (GROQ, GEMINI_ALT, LIGHTNING, GEMINI, NIM, QWEN, MINIMAX, FLINT),
}
ROLES = {
    "REQUIREMENT_ANALYSIS_AGENT": "reason", "PLANNING_AGENT": "reason", "ARCHITECTURE_AGENT": "reason",
    "DATABASE_AGENT": "review", "INTEGRATION_AGENT": "review", "REVIEW_CRITIC_AGENT": "review",
    "SECURITY_QUALITY_AGENT": "review", "PRODUCT_UX_PROTOTYPE_AGENT": "design", "FRONTEND_AGENT": "design",
    "BACKEND_AGENT": "code", "TESTING_AGENT": "code", "DEBUGGING_AGENT": "repair",
    "DOCUMENTATION_AGENT": "routine", "DEPLOYMENT_AGENT": "routine",
}
ALLOWED = frozenset(t for group in PROFILES.values() for t in group).union(SANDBASE)


def permitted(target):
    if target not in ALLOWED:
        return False
    if target[0] == "sandbase":
        return settings.free_sandbase
    if target[0] == "openrouter":
        return True
    return settings.app_env == "development" and {
        "nvidia": settings.free_nvidia_build, "groq": settings.free_groq, "gemini": settings.free_gemini
    }.get(target[0], False)


def credentials(name):
    return {"sandbase": settings.sandbase_api_key, "openrouter": settings.openrouter_api_key, "nvidia": settings.nvidia_api_key,
            "gemini": settings.gemini_api_key, "groq": settings.groq_api_key}.get(name)


def routes(role):
    return [t for t in PROFILES[ROLES.get(role, "routine")] + SANDBASE if permitted(t) and credentials(t[0])]


def model_key(target):
    # Keep rows short and independent from keys, prompts and user identifiers.
    return "model:" + hashlib.sha256("/".join(target).encode()).hexdigest()[:24]


def avoid_invalid_outputs(candidates, task):
    """Deprioritize only this task on routes that recently returned invalid data."""
    if not settings.llm_free_only:
        return candidates
    keys = {model_key((c.name, c.model, task)) for c in candidates}
    try:
        with SessionLocal() as db:
            stale = set(db.scalars(select(ProviderWindow.provider).where(
                ProviderWindow.provider.in_(keys), ProviderWindow.blocked_until > time.time())))
    except SQLAlchemyError:
        return candidates  # Request reservation still enforces hard limits.
    fresh = [c for c in candidates if model_key((c.name, c.model, task)) not in stale]
    return fresh if len({c.name for c in fresh}) >= 3 else sorted(
        candidates, key=lambda c: model_key((c.name, c.model, task)) in stale)


def record_invalid_output(candidate, task):
    if settings.llm_free_only and (candidate.name, candidate.model) in ALLOWED:
        window(model_key((candidate.name, candidate.model, task)), block=time.time() + 180)


def pause_model(provider, model, seconds):
    """Share route failures across workers without blocking sibling models."""
    if settings.llm_free_only and (provider, model) in ALLOWED:
        window(model_key((provider, model)), block=time.time() + seconds)


def pause_degraded_deployment(provider, model):
    # A wrapped NVIDIA outage also affects the corresponding direct route.
    target = (provider, model)
    pause_model(*target, 600)
    for direct, wrapped in ((ULTRA, OR_ULTRA), (NIM, LIGHTNING), (SUPER, OR_SUPER)):
        if target in (direct, wrapped):
            pause_model(*(wrapped if target == direct else direct), 600)
            break


# Only aggregate timing and reliability, never request or account data.
_health = {}
_health_lock = threading.Lock()


def record_health(candidate, elapsed, failed):
    target = candidate.name, candidate.model
    if target not in ALLOWED:
        return
    sample = min(5.0, elapsed / 15) + (6 if failed else 0)
    with _health_lock:
        now = time.monotonic()
        old, stamp = _health.get(target, (0, now))
        _health[target] = (0.6 * old * 2 ** (-(now - stamp) / 300) + 0.4 * sample, now)


def health_penalty(target):
    with _health_lock:
        now = time.monotonic()
        value, stamp = _health.get(target, (0, now))
        return value * 2 ** (-(now - stamp) / 300)


def select_routes(ordered, large=False):
    """Apply provider diversity after all task-specific preference changes."""
    reserve = next((c for c in ordered if c.name == "sandbase"), None)
    regular = [c for c in ordered if c.name != "sandbase"]
    selected = []
    while regular and len(selected) < (2 if reserve else 3):
        seen = {c.name for c in selected}
        choice = min(regular, key=lambda c: (large and c.name == "groq", c.name in seen))
        regular.remove(choice)
        selected.append(choice)
    if reserve:
        selected.append(reserve)
    return selected


def rank(candidates):
    """Prefer task fit, shift away from busy routes, then diversify the first backup."""
    from app.agents.llm.resilience import circuits
    candidates = list(candidates)
    if not candidates:
        return []
    targets = [(c.name, c.model) for c in candidates]
    keys = {k for t in targets for k in (t[0], model_key(t))}
    try:
        with SessionLocal() as db:
            rows = {r.provider: r for r in db.scalars(select(ProviderWindow).where(ProviderWindow.provider.in_(keys)))}
    except SQLAlchemyError:
        raise LLMRequestError("Free quota store unavailable") from None
    now = time.time()
    scores, waits = [], []
    for index, (candidate, target) in enumerate(zip(candidates, targets)):
        # A route is ready only when all three clocks have expired.
        delay = circuits.delay(candidate)
        for key, per_model in ((target[0], False), (model_key(target), True)):
            try:
                stats = usage(rows.get(key), target[0], now, per_model=per_model)
                if per_model:
                    local = stats
                else:
                    shared = stats
            except LLMRateLimitError as exc:
                delay = max(delay, exc.details["retry_after"])
        if delay:
            waits.append(LLMRateLimitError(
                f"{target[0]}: free route cooling down", provider=target[0], model=target[1],
                details={"retry_after": delay, "attempts": 0}))
            continue
        score = (index + health_penalty(target) + 2.5 * local["minute"] + 4 * shared["minute"] / shared["rpm"]
                 + 6 * shared["day"] / shared["daily"] + 0.1 * local["day"])
        scores.append((score, index, candidate))
    ordered = [c for _, _, c in sorted(scores)]
    if not ordered:
        raise min(waits, key=lambda e: e.details["retry_after"])
    # Keep the reserve provider out of normal workload balancing. Its two IDs
    # share an account and must not consume both fallback attempts.
    reserve = next((c for c in ordered if c.name == "sandbase"), None)
    ordered = [c for c in ordered if c.name != "sandbase"]
    if len(ordered) > 1:
        first = ordered[0]
        # The same NVIDIA model can appear on both endpoints. Prefer an
        # independent model and account, then an independent account.
        def diversity(candidate):
            aliases = {NIM: LIGHTNING[1], SUPER: OR_SUPER[1], ULTRA: OR_ULTRA[1]}
            same_model = (aliases.get((candidate.name, candidate.model), candidate.model)
                          == aliases.get((first.name, first.model), first.model))
            return candidate.name == first.name, same_model

        backup = min(ordered[1:], key=diversity)
        ordered.remove(backup)
        ordered.insert(1, backup)
        # Use a third independent account when available within the call budget.
        third = next((c for c in ordered[2:] if c.name not in {first.name, backup.name}), None)
        if third:
            ordered.remove(third)
            ordered.insert(2, third)
    if reserve:
        ordered.insert(2, reserve)
    return ordered


def check_target(provider, model, url, token):
    google = provider == "gemini"
    path = f"/v1beta/models/{model}:generateContent" if google else "/chat/completions"
    if not permitted((provider, model)) or url != ENDPOINTS[provider] + path:
        raise LLMRequestError("Blocked by free-only model or endpoint policy", provider=provider)
    if not credentials(provider) or token != ("" if google else "Bearer ") + credentials(provider):
        raise LLMAuthError("Dedicated provider credential required", provider=provider)


def reserve(provider, model, url, headers, payload):
    if not settings.llm_free_only:
        return
    google = provider == "gemini"
    check_target(provider, model, url, headers.get("x-goog-api-key" if google else "Authorization"))
    if ("models" in payload or ("model" in payload if google else payload.get("model") != model)
            or ("Authorization" if google else "x-goog-api-key") in headers):
        raise LLMRequestError("Unexpected model selection", provider=provider)
    if provider == "openrouter":
        payload["provider"] = {"max_price": {"prompt": 0, "completion": 0, "request": 0},
                               "require_parameters": True}
    window(provider, consume=True, model=model)


def observe(provider, headers):
    """Propagate confirmed account exhaustion to every model and worker."""
    if settings.llm_free_only and provider == "groq":
        waits = []
        for resource in ("tokens", "requests"):
            if headers.get("x-ratelimit-remaining-" + resource) != "0":
                continue
            raw = headers.get("x-ratelimit-reset-" + resource, "")
            match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+(?:\.\d+)?)s)?(?:(\d+)ms)?", raw)
            if match:
                waits.append(sum(float(n or 0) * scale for n, scale in zip(match.groups(), (3600, 60, 1, .001))))
        delay = math.ceil(max(waits, default=0))
        if 0 < delay <= 86400:
            window(provider, block=time.time() + delay)
            return delay
        return 0
    if not settings.llm_free_only or provider != "openrouter" or headers.get("x-ratelimit-remaining") != "0":
        return 0
    try:
        reset = int(headers.get("x-ratelimit-reset", "")) / 1000
    except (ValueError, OverflowError):
        return 0
    delay = math.ceil(reset - time.time())
    if not 0 < delay <= 86400:
        return 0
    window(provider, block=reset)
    return delay


def usage(row, provider, now, per_model=False):
    rpm, daily = {
        "openrouter": (settings.free_router_rpm, settings.free_router_daily),
        "sandbase": (settings.free_sandbase_rpm, settings.free_sandbase_daily),
        "groq": (settings.free_groq_rpm, settings.free_groq_daily),
        "gemini": (settings.free_gemini_rpm, settings.free_gemini_daily),
        "nvidia": (settings.free_nvidia_rpm, settings.free_nvidia_daily),
    }.get(provider, (settings.free_model_rpm, 1000))
    if per_model:
        rpm = min(rpm, settings.free_model_rpm)
    day = sorted(t for t in (row.requests if row else []) if t > now - 86400)
    minute = [t for t in day if t > now - 60]
    delay = max([0, math.ceil(row.blocked_until - now) if row else 0] + [
        math.ceil(bucket[-limit] + seconds - now)
        for bucket, limit, seconds in ((minute, rpm, 60), (day, daily, 86400)) if len(bucket) >= limit])
    if delay:
        raise LLMRateLimitError(f"{provider}: local free request budget reached", provider=provider,
                                details={"retry_after": delay})
    return {"minute": len(minute), "day": len(day), "rpm": rpm, "daily": daily}


def window(provider, *, consume=False, block=None, model=None):
    """Lock the provider before its model. Both reservations commit or neither does."""
    keys = [provider]
    if model:
        keys.append(model_key((provider, model)))
    try:
        with SessionLocal.begin() as db:
            for key in keys:
                if consume or block:
                    dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
                    db.execute(dialect.insert(ProviderWindow).values(provider=key, requests=[])
                               .on_conflict_do_nothing(index_elements=["provider"]))
                query = select(ProviderWindow).where(ProviderWindow.provider == key)
                row = db.scalar(query.with_for_update() if consume or block else query)
                if block:
                    row.blocked_until = max(row.blocked_until, block)
                    return
                now = time.time()
                result = usage(row, provider, now, per_model=key != provider)
                if consume:
                    row.requests = [t for t in row.requests if t > now - 86400] + [now]
            return result
    except SQLAlchemyError:
        raise LLMRequestError("Free quota store unavailable", provider=provider) from None


def sdk_provider(provider):
    """Select the initial route and compatible candidates for first-prompt failover."""
    primary = getattr(provider, "primary", provider)
    if not settings.llm_free_only:
        return primary
    from app.agents.llm.resilience import circuits
    eligible = []
    for candidate in getattr(provider, "free_candidates", [primary]):
        if candidate.name not in {"openrouter", "nvidia"}:
            continue
        if f"{candidate.name}/{candidate.model}" not in settings.opencode_models:
            continue
        try:
            check_target(candidate.name, candidate.model, candidate.base_url + "/chat/completions",
                         "Bearer " + candidate.api_key)
        except (LLMRateLimitError, LLMRequestError, LLMAuthError):
            continue
        if circuits.available(candidate):
            eligible.append(candidate)
    from app.services.opencode.runtime import ExecutionError
    try:
        ordered = rank(eligible)
    except (LLMRateLimitError, LLMRequestError):
        ordered = []
    if not ordered:
        raise ExecutionError("no_available_free_sdk_model")
    ordered[0].sdk_backups = ordered[1:]
    return ordered[0]
