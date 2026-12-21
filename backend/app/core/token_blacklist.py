"""JWT revocation list backing logout. Stores only SHA-256 hashes of revoked tokens
in Redis with TTL = remaining token lifetime (never raw tokens, never in Postgres)."""

import hashlib
import time

from app.core.security import decode_token_claims

KEY_PREFIX = "agentforge:revoked:"
class RevocationUnavailable(RuntimeError):
    pass


def _key(token: str) -> str:
    return KEY_PREFIX + hashlib.sha256(token.encode("utf-8")).hexdigest()


def revoke_token(token: str) -> bool:
    claims = decode_token_claims(token)
    if claims is None:
        return False
    ttl = max(int(claims.get("exp", 0)) - int(time.time()), 1)
    try:
        from app.workers.queue import get_redis

        get_redis().set(_key(token), "1", ex=ttl)
        return True
    except Exception as exc:
        raise RevocationUnavailable("Session verification temporarily unavailable") from exc


def is_revoked(token: str) -> bool:
    try:
        from app.workers.queue import get_redis

        return bool(get_redis().exists(_key(token)))
    except Exception as exc:
        raise RevocationUnavailable("Session verification temporarily unavailable") from exc
