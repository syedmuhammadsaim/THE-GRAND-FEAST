"""Staff and session models for role-based access control."""

from datetime import datetime

from pydantic import Field

from app.core.permissions import UserRole
from app.storage.repositories.base import BaseEntity


class StaffUser(BaseEntity):
    """Staff/Admin account persisted in data/staff/records.json."""

    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    password_hash: str
    role: UserRole = UserRole.ADMIN
    is_active: bool = True


class StaffSession(BaseEntity):
    """Server-side staff session persisted in data/staff/sessions.json."""

    staff_id: str
    token_hash: str
    expires_at: datetime
    is_revoked: bool = False
