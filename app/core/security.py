"""Security utilities: password hashing, token hashing, CSRF protection, and rate limiting."""

import base64
import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import status

from app.core.exceptions import AppError

PBKDF2_ITERATIONS = 600_000
PBKDF2_PREFIX = "pbkdf2_sha256"


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Hash a session or reset token with SHA-256 before persisting."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS, dklen=32
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    hash_b64 = base64.b64encode(derived).decode("ascii")
    return f"{PBKDF2_PREFIX}${PBKDF2_ITERATIONS}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        prefix, iter_str, salt_b64, hash_b64 = stored_hash.split("$", 3)
        if prefix != PBKDF2_PREFIX:
            return False
        iterations = int(iter_str)
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(hash_b64.encode("ascii"))
    except (ValueError, TypeError):
        return False

    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations, dklen=len(expected)
    )
    return hmac.compare_digest(derived, expected)


def generate_csrf_token(secret_key: str) -> str:
    """Generate a signed, timestamped CSRF token for browser forms."""
    nonce = secrets.token_urlsafe(16)
    ts = str(int(time.time()))
    payload = f"{nonce}.{ts}"
    sig = hmac.new(
        secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{payload}.{sig}"


def verify_csrf_token(token: str | None, secret_key: str, max_age_seconds: int = 7200) -> bool:
    """Verify an HMAC-signed CSRF token and check its age."""
    if not token or not isinstance(token, str):
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    nonce, ts_str, provided_sig = parts
    try:
        issued_at = int(ts_str)
    except ValueError:
        return False
    if time.time() - issued_at > max_age_seconds or issued_at > time.time() + 60:
        return False
    payload = f"{nonce}.{ts_str}"
    expected_sig = hmac.new(
        secret_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


class RateLimiter:
    """Thread-safe sliding-window rate limiter for auth and reset endpoints."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(
        self,
        key: str,
        *,
        max_attempts: int = 5,
        window_seconds: int = 300,
    ) -> None:
        """Record an attempt and raise 429 if the window limit is exceeded."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._attempts[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= max_attempts:
                raise AppError(
                    message="Too many attempts. Please wait a few minutes and try again.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    code="RATE_LIMITED",
                )
            bucket.append(now)

    def reset(self, key: str) -> None:
        """Clear recorded attempts for a key after successful authentication."""
        with self._lock:
            self._attempts.pop(key, None)


auth_rate_limiter = RateLimiter()
