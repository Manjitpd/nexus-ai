import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import AppError

DEFAULT_JWT_SECRET = "replace-with-a-random-string-at-least-32-bytes"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(employee_id: uuid.UUID, *, expires_minutes: int | None = None) -> tuple[str, int]:
    settings = get_settings()
    if settings.app_env == "production" and settings.jwt_secret in {"", DEFAULT_JWT_SECRET}:
        raise AppError(500, "jwt_not_configured", "JWT secret is not configured.")

    minutes = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=minutes)
    payload = {"sub": str(employee_id), "iat": int(now.timestamp()), "exp": int(expires_at.timestamp())}
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, max(minutes, 0) * 60


def decode_access_token(token: str) -> uuid.UUID:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "token_expired", "Session expired. Sign in again.") from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(401, "token_invalid", "Authentication token is invalid.") from exc

    subject = payload.get("sub")
    try:
        return uuid.UUID(str(subject))
    except ValueError as exc:
        raise AppError(401, "token_invalid", "Authentication token is invalid.") from exc
