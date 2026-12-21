"""Process-local circuit breaker for native provider HTTP calls."""
import hashlib
import math
import random
import threading
import time
from email.utils import parsedate_to_datetime

from app.agents.llm.base import LLMAPIError
from app.core.config import settings


def retry_after(value):
    if not value:
        return 0
    try:
        if value.strip().isdigit():
            return min(86400, int(value))
        return min(86400, max(0, math.ceil(parsedate_to_datetime(value).timestamp() - time.time())))
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def recovery_delay(attempt, exc):
    base = min(120, settings.provider_recovery_seconds * 2 ** attempt)
    return max(math.ceil(base + random.uniform(0, base / 4)), exc.details.get("retry_after", 0))


class Circuits:
    def __init__(self):
        self.lock = threading.Lock()
        self.states = {}

    def available(self, candidate):
        return self.delay(candidate) == 0

    def delay(self, candidate):
        google = candidate.name == "gemini"
        path = f"/v1beta/models/{candidate.model}:generateContent" if google else "/chat/completions"
        credential = candidate.api_key if google else "Bearer " + candidate.api_key
        key = (candidate.name, candidate.model, candidate.base_url + path,
               hashlib.sha256(credential.encode()).digest())
        with self.lock:
            state = self.states.get(key)
            if state is None:
                return 0
            return max(int(state[1]), math.ceil(state[0] - time.monotonic()))

    def enter(self, provider, model, url, headers):
        credential = headers.get("Authorization") or headers.get("x-goog-api-key", "")
        key = (provider, model, url, hashlib.sha256(credential.encode()).digest())
        with self.lock:
            state = self.states.get(key)
            if state is not None:
                remaining = state[0] - time.monotonic()
                if remaining > 0 or state[1]:
                    raise LLMAPIError(f"{provider}: temporarily unavailable", provider=provider, model=model,
                                      details={"retry_after": max(1, math.ceil(remaining)), "circuit_open": True})
                state[1] = True  # only one probe after cooldown
            return key, state

    def finish(self, ticket, error):
        key, original = ticket
        with self.lock:
            if self.states.get(key) is not original:
                return  # late response from before the circuit opened
            if error is not None and error.retryable:
                cooldown = max(settings.provider_cooldown_seconds, error.details.get("retry_after", 0))
                self.states[key] = [time.monotonic() + cooldown, False]
                error.details["retry_after"] = cooldown
            else:
                self.states.pop(key, None)


circuits = Circuits()
