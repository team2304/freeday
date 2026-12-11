"""Password hashing and login tokens."""

import threading
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

TOKEN_LIFETIME = timedelta(days=7)
ALGORITHM = "HS256"

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
# Each hash takes 64 MiB. A burst of logins must wait its turn, not exhaust a 512 MB host (D38).
_slots = threading.BoundedSemaphore(2)
# Verified when the email is unknown, so both failures take about as long.
_DUMMY_HASH = _hasher.hash("no account has this password")


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        with _slots:
            _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return password_hash is not None


def create_token(user_id: int) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + TOKEN_LIFETIME}
    return jwt.encode(claims, get_settings().jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def read_token(token: str) -> int | None:
    """Return the user id, or None if the token is expired, altered or malformed."""
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],  # never trust the algorithm named inside the token
            options={"require": ["sub", "exp"]},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
