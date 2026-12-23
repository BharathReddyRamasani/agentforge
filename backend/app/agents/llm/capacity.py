"""Conservative pre-dispatch estimates. Never persist prompts or credentials."""
import json
import math

from sqlalchemy.dialects import postgresql, sqlite

from app.agents.llm.base import LLMContextLengthError, LLMRateLimitError
from app.models.execution import ProviderWindow

# Input and output neurons per million tokens.
RATES = {
    "@cf/qwen/qwen2.5-coder-32b-instruct": (60000, 90909),
    "@cf/openai/gpt-oss-20b": (18182, 27273),
    "@cf/openai/gpt-oss-120b": (31818, 68182),
}


def estimate(provider, model, payload):
    if provider not in {"groq", "cloudflare"}:
        return 0
    size = len(json.dumps(payload["messages"], ensure_ascii=False).encode())
    prompt = math.ceil(size / 3) + 128
    requested = payload["max_tokens"]
    available = 7600 - prompt if provider == "groq" else min(8192, 32000 - prompt)
    if available < min(1024, requested):
        raise LLMContextLengthError("Prompt leaves insufficient free output capacity",
                                    provider=provider, model=model,
                                    details={"attempts": 0, "local_quota": True})
    output = payload["max_tokens"] = min(requested, available)
    if provider == "groq":
        return prompt + output
    incoming, outgoing = RATES[model]
    return math.ceil((prompt * incoming + output * outgoing) / 1_000_000)


def locked_row(db, key):
    dialect = postgresql if db.get_bind().dialect.name == "postgresql" else sqlite
    db.execute(dialect.insert(ProviderWindow).values(provider=key, requests=[])
               .on_conflict_do_nothing(index_elements=["provider"]))
    return db.get(ProviderWindow, key, with_for_update=True)


def reserve_units(db, provider, units, now):
    """Charge the maximum planned output even on timeout. Called under provider lock."""
    row = locked_row(db, "units:" + provider)
    midnight = now - now % 86400
    start = midnight if provider == "cloudflare" else now - 86400
    history = sorted((t, cost) for t, cost in row.requests if t >= start)
    retry = 0
    if provider == "cloudflare":
        if sum(cost for _, cost in history) + units > 9000:
            retry = midnight + 86400
    else:
        for period, limit in ((60, 8000), (86400, 200000)):
            total = units
            for t, cost in reversed(history):
                if t <= now - period:
                    break
                total += cost
                if total > limit:
                    retry = max(retry, t + period)
                    break
    if retry:
        raise LLMRateLimitError(f"{provider} free inference capacity reserved", provider=provider,
                                details={"attempts": 0, "local_quota": True,
                                         "retry_after": math.ceil(retry - now)})
    row.requests = history + [(now, units)]
