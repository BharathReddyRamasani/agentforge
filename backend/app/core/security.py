"""Authentication security: password hashing and JWT handling."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import bcrypt
import hashlib
import base64
import jwt

from app.core.config import settings

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    digest = base64.b64encode(hashlib.sha256(password.encode()).digest())
    return "bcrypt-sha256:" + bcrypt.hashpw(digest, bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        if password_hash.startswith("bcrypt-sha256:"):
            digest = base64.b64encode(hashlib.sha256(password.encode()).digest())
            return bcrypt.checkpw(digest, password_hash.removeprefix("bcrypt-sha256:").encode())
        return bcrypt.checkpw(password.encode()[:72], password_hash.encode())
    except ValueError:
        return False


def create_access_token(subject: str, expires_minutes: int | None = None) -> str:
    issued = datetime.now(timezone.utc)
    expire = issued + timedelta(
        minutes=expires_minutes or settings.access_token_expire_minutes
    )
    # JWT timestamps have second precision. Logout must revoke only this login.
    payload = {"sub": subject, "exp": expire, "iat": issued, "jti": uuid4().hex}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> str | None:
    claims = decode_token_claims(token)
    return claims.get("sub") if claims else None


def decode_token_claims(token: str) -> dict | None:
    """Verify signature + expiry and return claims (used by logout TTL computation)."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        return dict(payload)
    except jwt.PyJWTError:
        return None
