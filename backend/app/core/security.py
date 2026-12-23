from datetime import datetime, timedelta, timezone
from typing import Any
import hashlib
import secrets

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def _create_token(subject: str, expires_delta: timedelta, extra_claims: dict[str, Any] | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {"sub": subject, "iat": now, "exp": now + expires_delta}
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(subject: str, org_id: str | None = None) -> str:
    return _create_token(
        subject,
        timedelta(minutes=settings.access_token_expire_minutes),
        extra_claims={"type": "access", "org_id": org_id},
    )


def create_refresh_token(subject: str) -> str:
    return _create_token(
        subject,
        timedelta(days=settings.refresh_token_expire_days),
        extra_claims={"type": "refresh"},
    )


def decode_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None


def generate_api_key() -> str:
    """Returns (raw_key). Only the hash is ever stored — the raw value is
    shown to the user exactly once at creation time, same convention as
    GitHub/Stripe API keys."""
    return f"dvmd_{secrets.token_urlsafe(32)}"


def hash_api_key(raw_key: str) -> str:
    # SHA-256, not bcrypt: API keys are already high-entropy random tokens
    # (not human-chosen passwords), so there's no offline-guessing risk to
    # defend against with a slow hash — and a fast hash is what you want
    # for a lookup that runs on every single API-key-authenticated request.
    return hashlib.sha256(raw_key.encode()).hexdigest()
