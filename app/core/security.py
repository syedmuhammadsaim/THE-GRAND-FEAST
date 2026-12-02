"""Security utilities foundation (expanded in Phase 4)."""

import secrets


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically secure random token."""
    return secrets.token_urlsafe(nbytes)
