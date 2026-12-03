"""Immutable activity audit logging service."""

from app.config import Settings
from app.models.audit import AuditLog
from app.storage.json_store import generate_record_id
from app.storage.registry import StorageManager
from app.storage.repositories.base import PaginatedResult


class AuditService:
    """Records and queries immutable administrative audit logs."""

    def __init__(self, settings: Settings) -> None:
        manager = StorageManager(settings.data_path)
        self.repo = manager.get_repository("audit_logs", AuditLog, id_prefix="aud")

    def log(
        self,
        *,
        actor_id: str,
        actor_email: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str = "",
        details: str = "",
    ) -> AuditLog:
        """Append a new immutable audit log record."""
        entry = AuditLog(
            id=generate_record_id("aud"),
            actor_id=actor_id,
            actor_email=actor_email,
            actor_role=actor_role,
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details[:500],
        )
        return self.repo.create(entry)

    def list_logs(
        self,
        *,
        search: str | None = None,
        page: int = 1,
        page_size: int = 30,
    ) -> PaginatedResult[AuditLog]:
        """Return paginated audit logs sorted newest first."""
        return self.repo.query(
            search=search,
            search_fields=("actor_email", "action", "target_type", "target_id", "details"),
            sort_key=lambda a: a.created_at,
            descending=True,
            page=page,
            page_size=page_size,
        )
