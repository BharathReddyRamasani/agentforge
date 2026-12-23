"""LLM provider factory: configuration-driven selection, per-agent overrides,
and explicit opt-in fallback. Never silently switches providers."""

import os
import re
import time

from app.agents.llm.base import BaseLLMProvider, LLMContextLengthError, LLMError, LLMValidationError, LLMModelNotFoundError
from app.agents.llm.model_registry import PROVIDERS, supported_providers
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("agentforge.llm")


def agent_env_key(agent_name: str | None) -> str:
    """Map an agent display name to its env-override suffix, e.g. 'Planning Agent' -> 'PLANNING_AGENT'."""
    if not agent_name:
        return ""
    return re.sub(r"[^A-Z0-9]+", "_", agent_name.upper()).strip("_")


class FallbackLLMProvider(BaseLLMProvider):
    """Wraps primary + explicitly configured fallback. Fails over only on transient or
    model-availability errors and exhausted structured-output attempts with a real secondary."""

    name = "fallback"

    def __init__(self, primary: BaseLLMProvider, fallback: BaseLLMProvider):
        super().__init__()
        self.primary = primary
        self.fallback = fallback
        self.supports_structured_output = primary.supports_structured_output
        self.supports_streaming = primary.supports_streaming

    def _should_fallback(self, err: Exception) -> bool:
        return isinstance(err, LLMError) and (err.retryable or isinstance(err, LLMModelNotFoundError))

    def complete(self, system: str, user: str, temperature=None, max_tokens=None, timeout=None) -> str:
        try:
            text = self.primary.complete(system, user, temperature, max_tokens, timeout)
            self.last_usage = dict(self.primary.last_usage or {})
            return text
        except Exception as exc:
            if not self._should_fallback(exc):
                raise
            logger.warning(
                "primary provider failed, using configured fallback",
                extra={"event": "llm_fallback", "error": getattr(exc, "code", type(exc).__name__)},
            )
            text = self.fallback.complete(system, user, temperature, max_tokens, timeout)
            self.last_usage = dict(self.fallback.last_usage or {})
            return text

    def complete_json(self, system, payload, schema, task_name, max_retries=2):
        """Dispatch complete_json through primary first (preserves mock handler dispatch),
        then try the configured secondary for availability or exhausted live schema retries."""
        try:
            result, usage = self.primary.complete_json(system, payload, schema, task_name, max_retries)
            self.last_usage = dict(usage or self.primary.last_usage or {})
            return result, usage
        except Exception as exc:
            self.last_usage = dict(self.primary.last_usage or {})
            invalid_live_output = isinstance(exc, LLMValidationError) and self.fallback.name != "mock"
            if not invalid_live_output and not self._should_fallback(exc):
                raise
            logger.warning(
                "primary complete_json failed, using configured fallback",
                extra={"event": "llm_fallback_json", "error": getattr(exc, "code", type(exc).__name__)},
            )
            try:
                result, usage = self.fallback.complete_json(system, payload, schema, task_name, max_retries)
            except Exception as secondary:
                if isinstance(secondary, LLMError):
                    secondary.details["attempts"] = exc.details.get("attempts", 1) + secondary.details.get("attempts", 1)
                if getattr(self.fallback, "last_usage", None):
                    self.last_usage = dict(self.fallback.last_usage or {})
                raise
            usage = {**usage, "attempt": exc.details.get("attempts", 1) + usage.get("attempt", 1),
                     "fallback_from": self.primary.name, "primary_model": getattr(self.primary, "model", None),
                     "fallback_reason": getattr(exc, "code", type(exc).__name__)}
            self.last_usage = usage
            return result, usage


class FreePool(BaseLLMProvider):
    """Re-rank for each inference. Never recurse through an unbounded fallback chain."""
    name = "free_pool"

    def __init__(self, candidates):
        super().__init__()
        self.free_candidates = candidates
        self.primary = candidates[0]

    def _run(self, method, *args, **kwargs):
        from app.agents.llm.base import LLMAPIError, LLMModelUnavailableError, LLMTimeoutError
        from app.agents.llm.free import (FLINT, LIGHTNING, avoid_invalid_outputs, pause_degraded_deployment,
                                         pause_model, pause_timeout, rank, record_health, record_invalid_output, select_routes)
        from app.agents.llm.http import local_elapsed, pool_call, pool_deadline, pool_slots
        failures = []
        prior_attempts = 0
        candidates = self.free_candidates
        if method == "complete_json" and args[3] == "design_prototype_journeys":
            candidates = sorted(candidates, key=lambda c: (c.name, c.model) != LIGHTNING)
        elif method == "complete_json" and args[3] == "implement_working_prototype":
            candidates = sorted(candidates, key=lambda c: (c.name, c.model) != FLINT)
        token = pool_call.set(True)
        slots = pool_slots.set(1)
        from app.agents.llm.policy import policy
        task = args[3] if method == "complete_json" else ""
        budget = policy(task).total - local_elapsed.get()
        deadline = pool_deadline.set(time.monotonic() + budget)
        try:
            ordered = rank(candidates, task)
            request = args[1].get("input", {}) if method == "complete_json" else {}
            large = False
            if method == "complete_json":
                import json
                # Conservative byte-based estimate, including the structured response schema.
                size = len(args[0].encode()) + len(json.dumps(
                    [args[1], args[2].model_json_schema()], default=str, ensure_ascii=False).encode())
                large = (size + 3) // 4 > 6000
                if size > 20000:
                    ordered = [c for c in ordered if c.name != "groq"] or ordered
            if (method == "complete_json" and args[3] == "implement_working_prototype"
                    and args[2].__name__ == "PreviewBehavior" and len(request.get("journeys", [])) <= 2):
                # Prefer an eligible fast route for short handlers. Keep the best
                # independent backup and respect cooldowns enforced by rank().
                fast = next((c for c in ordered if c.name in {"gemini", "groq"}), None)
                if fast:
                    ordered = [fast] + [c for c in ordered if c.name != fast.name] + [
                        c for c in ordered if c.name == fast.name and c is not fast]
            if request.get("browser_failure") or request.get("missing_interactions"):
                previous = ((self.last_usage or {}).get("provider"), (self.last_usage or {}).get("model"))
                ordered.sort(key=lambda c: (c.name, c.model) == previous)
            if (method == "complete_json" and args[3] in {"design_prototype_journeys", "implement_working_prototype"}
                    and not any(c.name in {"gemini", "groq"} for c in ordered[:2])):
                # Keep the best candidate, but avoid two slow routes before the reserve.
                fast = next((c for c in ordered[2:] if c.name in {"gemini", "groq"}), None)
                if fast:
                    ordered.remove(fast)
                    ordered.insert(1, fast)
            if method == "complete_json":
                ordered = avoid_invalid_outputs(ordered, args[3])
            ranked = select_routes(ordered, large)
            if large and method == "complete_json" and args[3] in {
                "design_prototype_journeys", "implement_working_prototype", "diagnose_failure",
                "design_frontend", "design_backend", "generate_tests"
            }:
                # Prefer a smaller checkpointed retry over a third large request.
                ranked = ranked[:2]
                kwargs["max_retries"] = 0
            reserve = any(c.name == "sandbase" for c in ranked)
            if method == "complete_json" and (reserve or len({c.name for c in ranked}) == 3):
                # Spend the three attempts on separate providers before repeating a bad response.
                kwargs["max_retries"] = 0
            # Give each eligible model one chance before spending the script budget
            # correcting an invalid response on the same route.
            if (method == "complete_json" and args[3] == "implement_working_prototype"
                    and args[2].__name__ == "PreviewBehavior" and len(ranked) == 3):
                kwargs["max_retries"] = 0
            skipped = set()
            for index, candidate in enumerate(ranked):
                if candidate.name in skipped:
                    continue
                pool_slots.set(len(ranked) - index)
                # Reserve a fallback call even if the primary needs a correction.
                if prior_attempts >= 3:
                    break
                if failures and pool_deadline.get() - time.monotonic() < 5:
                    if not isinstance(failures[-1][1], LLMValidationError):
                        raise LLMTimeoutError(
                            f"Free model request budget exhausted after {prior_attempts} attempt(s) "
                            f"on {failures[-1][0].name}/{failures[-1][0].model}.",
                            provider=failures[-1][0].name, model=failures[-1][0].model,
                            details={"attempts": prior_attempts, "pool_timeout": True},
                        )
                    break
                if method == "complete_json":
                    kwargs["max_retries"] = min(kwargs["max_retries"], 2 - prior_attempts)
                started = time.monotonic()
                try:
                    value = getattr(candidate, method)(*args, **kwargs)
                except LLMError as exc:
                    if not any(exc.details.get(k) for k in ("circuit_open", "budget_exhausted", "local_quota")):
                        record_health(candidate, time.monotonic() - started, True, task)
                    if exc.details.get("local_quota") and exc.details.get("attempts") == 0:
                        # A local refusal spends no outbound attempt. Replace the
                        # slot with an independent provider when one is available.
                        skipped.add(candidate.name)
                        used = {c.name for c in ranked}
                        replacement = next((c for c in ordered if c.name not in used), None)
                        if replacement:
                            ranked.append(replacement)
                    prior_attempts += int(exc.details.get("attempts", 1))
                    exc.details["attempts"] = prior_attempts
                    if not exc.retryable and not isinstance(exc, (LLMValidationError, LLMModelNotFoundError, LLMContextLengthError)):
                        raise
                    if method == "complete_json" and isinstance(exc, LLMValidationError):
                        record_invalid_output(candidate, args[3])
                    if isinstance(exc, LLMTimeoutError) and not exc.details.get("budget_exhausted"):
                        pause_timeout(candidate.name, candidate.model)
                    elif isinstance(exc, LLMModelUnavailableError):
                        pause_degraded_deployment(candidate.name, candidate.model)
                    elif type(exc) is LLMAPIError and not exc.details.get("circuit_open"):
                        pause_model(candidate.name, candidate.model, max(30, exc.details.get("retry_after", 0)))
                    elif isinstance(exc, LLMModelNotFoundError):
                        pause_model(candidate.name, candidate.model, 3600)
                    if (method == "complete_json" and isinstance(exc, LLMValidationError)
                            and args[3] == "design_prototype_journeys"
                            and any(reason in str(exc) for reason in (
                                "Bind only existing", "Local actions need", "Conflicting actions",
                                "Supply input controls", "Reservations need", "reservation choices"))):
                        # Keep acceptance steps intact. The implementation agent can supply
                        # behavior when the optional local shortcut cannot be bound safely.
                        args = (args[0], {**args[1], "input": {**args[1].get("input", {}),
                            "binding_recovery": "Omit local_actions. Keep all real input, click and expect steps."}},
                            *args[2:])
                    if (method == "complete_json" and isinstance(exc, LLMValidationError)
                            and args[3] == "design_prototype_journeys"
                            and any(reason in str(exc) for reason in (
                                "Invalid control ID", "Navigation IDs are reserved", ".target:",
                                "Exercise a user action", "Use distinct targets"))):
                        args = (args[0], {**args[1], "input": {**args[1].get("input", {}),
                            "target_recovery": "Use screen for page context. Test a real app click and visible outcome. "
                                               "Use simple IDs like submit-btn and result-text."}}, *args[2:])
                    if (method == "complete_json" and isinstance(exc, LLMValidationError)
                            and args[3] == "design_prototype_journeys" and "visibility placeholder" in str(exc)):
                        args = (args[0], {**args[1], "input": {**args[1].get("input", {}),
                            "target_recovery": "Expect concrete computed text in the container. Never use visible as the expected text."}}, *args[2:])
                    if (method == "complete_json" and isinstance(exc, LLMValidationError)
                            and args[3] == "implement_working_prototype" and args[2].__name__ == "PreviewBehavior"):
                        args = (args[0], {**args[1], "input": {**args[1].get("input", {}),
                            "format_recovery": "Return complete, compact event handlers. Keep all state in memory. "
                                               "Use preview.get for existing controls. No document replacement, "
                                               "script tags, persistent storage or explanations."}}, *args[2:])
                    if method == "complete_json" and exc.details.get("truncated"):
                        kwargs["recover_length"] = True
                    failures.append((candidate, exc))
                    logger.warning("Free model unavailable", extra={
                        "event": "llm_pool_retry", "error": f"{candidate.name}/{candidate.model} {exc.code}"})
                    if exc.details.get("budget_exhausted"):
                        break
                    continue
                record_health(candidate, time.monotonic() - started, False, task)
                usage = dict(value[1] if method == "complete_json" else candidate.last_usage or {})
                usage.update(provider=candidate.name, model=candidate.model,
                             attempt=prior_attempts + int(usage.get("attempt", 1)))
                if failures:
                    first, error = failures[0]
                    usage.update(fallback_from=first.name, primary_model=first.model, fallback_reason=error.code)
                self.last_usage = usage
                return (value[0], usage) if method == "complete_json" else value
            last = failures[-1][1]
            timeouts = [error for _, error in failures if isinstance(error, LLMTimeoutError)]
            if timeouts and (last.retryable or isinstance(last, LLMModelNotFoundError)):
                summary = ", ".join(f"{c.name}/{c.model} ({e.code})" for c, e in failures
                                    if not e.details.get("budget_exhausted"))
                raise LLMTimeoutError(
                    f"AI generation timed out. {prior_attempts} attempts: {summary}",
                    provider=timeouts[-1].provider, model=timeouts[-1].model,
                    details={**last.details, "attempts": prior_attempts, "pool_timeout": True},
                ) from last
            if isinstance(last, LLMValidationError):
                raise LLMValidationError(
                    f"{prior_attempts} attempts across {len(failures)} free model(s). {last}",
                    provider=last.provider, model=last.model, details=last.details,
                ) from last
            raise last
        finally:
            pool_slots.reset(slots)
            pool_deadline.reset(deadline)
            pool_call.reset(token)

    def complete(self, system, user, temperature=None, max_tokens=None, timeout=None):
        return self._run("complete", system, user, temperature, max_tokens, timeout)

    def complete_json(self, system, payload, schema, task_name, max_retries=2):
        return self._run("complete_json", system, payload, schema, task_name, max_retries=min(1, max_retries))


def _build_adapter(provider: str, model: str) -> BaseLLMProvider:
    if provider == "mock":
        from app.agents.llm.mock import MockLLMProvider

        return MockLLMProvider()
    if provider in ("opencode_zen", "opencode-zen", "zen"):
        from app.agents.llm.opencode_zen import OpenCodeZenProvider

        return OpenCodeZenProvider(model=model or None)
    if provider == "openrouter":
        from app.agents.llm.openrouter import OpenRouterProvider

        return OpenRouterProvider(model=model or None)
    if provider in ("nvidia", "nim"):
        from app.agents.llm.nvidia import NvidiaProvider

        return NvidiaProvider(model=model or None)
    if provider in ("openai", "openai-compatible", "opencode"):
        from app.agents.llm.openai_compat import OpenAICompatibleLLMProvider

        return OpenAICompatibleLLMProvider(model=model or None)
    if provider == "sandbase":
        from app.agents.llm.openai_compat import SandBaseProvider

        return SandBaseProvider(model=model or None)
    if provider == "cloudflare":
        from app.agents.llm.openai_compat import CloudflareProvider

        return CloudflareProvider(model)
    if provider == "groq":
        from app.agents.llm.openai_compat import GroqProvider

        return GroqProvider(model=model or None)
    if provider in ("gemini", "google"):
        from app.agents.llm.gemini import GeminiProvider

        return GeminiProvider(model=model or None)
    raise ValueError(
        f"Unknown LLM provider '{provider}'. Supported: {', '.join(supported_providers())}. "
        "Set LLM_PROVIDER (or LLM_PRIMARY_PROVIDER) to one of them."
    )


def get_llm_provider(agent_name: str | None = None) -> BaseLLMProvider:
    """Resolve the provider for an agent run.

    Precedence: per-agent env (LLM_PROVIDER_<AGENT> / LLM_MODEL_<AGENT>) >
    os.environ LLM_PRIMARY_PROVIDER / LLM_PROVIDER > settings.
    An explicitly configured LLM_FALLBACK_PROVIDER wraps the primary;
    otherwise failures are raised clearly.
    """
    if getattr(settings, "llm_local_only", False):
        raise LLMError("This operation needs AI. Local-only mode supports private record trackers with named text fields.")
    key = agent_env_key(agent_name)
    if getattr(settings, "llm_free_only", False):
        from app.agents.llm.free import routes, endpoint
        from app.agents.llm.base import LLMAuthError

        candidates = []
        for name, target in routes(key):
            adapter = _build_adapter(name, target)
            if adapter.base_url != endpoint(name):
                raise ValueError("Free-only mode requires the official provider endpoint")
            candidates.append(adapter)
        if not candidates:
            raise LLMAuthError("Free-only routing requires an eligible provider key")
        return FreePool(candidates)

    provider = os.environ.get(f"LLM_PROVIDER_{key}", "") if key else ""
    model = os.environ.get(f"LLM_MODEL_{key}", "") if key else ""
    provider = provider or settings.llm_primary_provider or settings.llm_provider or "openrouter"
    provider = provider.lower()
    model = model or settings.llm_model
    if settings.app_env == "production" and provider == "mock":
        raise ValueError("Mock inference is available only in development and tests")
    primary = _build_adapter(provider, model)

    fallback_name = (settings.llm_fallback_provider or "").lower()
    fallback_model = settings.llm_fallback_model or model
    different_target = (fallback_name, fallback_model) != (provider, model)
    if different_target and fallback_name in PROVIDERS and fallback_name != "mock":
        # Never wrap mock with a live network fallback — it defeats test isolation
        if provider == "mock":
            return primary
        fallback = _build_adapter(fallback_name, fallback_model)
        logger.info(
            "LLM fallback configured",
            extra={"event": "llm_fallback_config", "error": f"{provider}->{fallback_name}"},
        )
        return FallbackLLMProvider(primary, fallback)
    return primary
