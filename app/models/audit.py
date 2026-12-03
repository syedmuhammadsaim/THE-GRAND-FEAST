"""Audit log domain model persisted in data/audit_logs/records.json."""

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class AuditLog(BaseEntity):
    """Immutable administrative activity log entry."""

    actor_id: str
    actor_email: str
    actor_role: str
    action: str = Field(min_length=2, max_length=120)
    target_type: str = Field(min_length=2, max_length=60)
    target_id: str = Field(default="")
    details: str = Field(default="", max_length=500)
