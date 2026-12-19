
from datetime import datetime, timedelta, timezone
import jwt
from pwdlib import PasswordHash

from app.config import settings, validate_jwt_secret_key

password_hash = PasswordHash.recommended()


def _get_jwt_secret_key() -> str:
    return validate_jwt_secret_key(settings.jwt_secret_key)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(
    user_id: str,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token for an authenticated user."""
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload = {
        "sub": user_id,
        "role": role,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(
        payload,
        _get_jwt_secret_key(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    return jwt.decode(
        token,
        _get_jwt_secret_key(),
        algorithms=[settings.jwt_algorithm],
    )
