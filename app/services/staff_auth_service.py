"""Staff authentication, session management, and RBAC staff management service."""

from datetime import UTC, datetime, timedelta

from fastapi import status

from app.config import Settings
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    UnauthorizedError,
    ValidationError,
)
from app.core.permissions import UserRole
from app.core.security import (
    auth_rate_limiter,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.staff import StaffSession, StaffUser
from app.services.audit_service import AuditService
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


class StaffAuthService:
    """Manages staff/admin authentication, sessions, and role permissions."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        staff_dir = settings.data_path / "staff"
        self.staff_repo = JsonRepository(
            JsonStore(staff_dir, "staff", filename="records.json"),
            StaffUser,
            id_prefix="stf",
        )
        self.session_repo = JsonRepository(
            JsonStore(staff_dir, "staff_sessions", filename="sessions.json"),
            StaffSession,
            id_prefix="stfs",
        )
        self.audit = AuditService(settings)

    def _find_by_email(self, email: str) -> StaffUser | None:
        normalized = email.strip().lower()
        for member in self.staff_repo.list_all():
            if member.email.lower() == normalized:
                return member
        return None

    def create_staff(
        self,
        *,
        full_name: str,
        email: str,
        password: str,
        role: UserRole,
        actor: StaffUser | None = None,
    ) -> StaffUser:
        """Create a new staff/admin account."""
        if role == UserRole.CUSTOMER:
            raise ValidationError("Cannot assign customer role to staff account.")
        if self._find_by_email(email) is not None:
            raise AppError(
                "A staff account with this email already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="STAFF_EMAIL_EXISTS",
            )
        if (
            actor is not None
            and role == UserRole.SUPER_ADMIN
            and actor.role != UserRole.SUPER_ADMIN
        ):
            raise ForbiddenError("Only a Super Admin can create a Super Admin account.")

        staff = self.staff_repo.create(
            StaffUser(
                id=generate_record_id("stf"),
                full_name=full_name.strip(),
                email=email.strip().lower(),
                password_hash=hash_password(password),
                role=role,
            )
        )
        if actor is not None:
            self.audit.log(
                actor_id=actor.id,
                actor_email=actor.email,
                actor_role=actor.role.value,
                action="staff.create",
                target_type="staff",
                target_id=staff.id,
                details=f"Created {staff.email} with role {staff.role.value}",
            )
        return staff

    def login(
        self, email: str, password: str, *, client_ip: str = "unknown"
    ) -> tuple[StaffUser, str]:
        """Authenticate staff credentials and issue a server-side staff session."""
        normalized = email.strip().lower()
        rate_key = f"staff_login:{client_ip}:{normalized}"
        auth_rate_limiter.check_and_record(rate_key, max_attempts=5, window_seconds=300)

        staff = self._find_by_email(normalized)
        if staff is None or not verify_password(password, staff.password_hash):
            raise UnauthorizedError("Invalid staff email or password.")
        if not staff.is_active:
            raise ForbiddenError("This staff account is deactivated.")

        auth_rate_limiter.reset(rate_key)
        raw_token = generate_secure_token(32)
        self.session_repo.create(
            StaffSession(
                id=generate_record_id("stfs"),
                staff_id=staff.id,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(hours=12),
            )
        )
        self.audit.log(
            actor_id=staff.id,
            actor_email=staff.email,
            actor_role=staff.role.value,
            action="staff.login",
            target_type="staff",
            target_id=staff.id,
        )
        return staff, raw_token

    def logout(self, raw_token: str | None, actor: StaffUser | None = None) -> None:
        """Revoke staff session token."""
        if raw_token:
            target_hash = hash_token(raw_token)
            for sess in self.session_repo.list_all():
                if sess.token_hash == target_hash and not sess.is_revoked:
                    self.session_repo.update(sess.id, {"is_revoked": True})
        if actor is not None:
            self.audit.log(
                actor_id=actor.id,
                actor_email=actor.email,
                actor_role=actor.role.value,
                action="staff.logout",
                target_type="staff",
                target_id=actor.id,
            )

    def update_staff_role(
        self, target_id: str, new_role: UserRole, *, actor: StaffUser
    ) -> StaffUser:
        """Update another staff member's role. Self-role modification is strictly forbidden."""
        if target_id == actor.id:
            raise ForbiddenError("Staff members cannot change their own role.")
        if new_role == UserRole.CUSTOMER:
            raise ValidationError("Invalid staff role.")
        if new_role == UserRole.SUPER_ADMIN and actor.role != UserRole.SUPER_ADMIN:
            raise ForbiddenError("Only a Super Admin can grant Super Admin privileges.")

        target = self.staff_repo.get_or_raise(target_id)
        if target.role == UserRole.SUPER_ADMIN and actor.role != UserRole.SUPER_ADMIN:
            raise ForbiddenError("Only a Super Admin can modify another Super Admin.")

        updated = self.staff_repo.update(target_id, {"role": new_role})
        self.audit.log(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="staff.role_change",
            target_type="staff",
            target_id=target_id,
            details=f"Changed role from {target.role.value} to {new_role.value}",
        )
        return updated

    def set_staff_active(
        self, target_id: str, is_active: bool, *, actor: StaffUser
    ) -> StaffUser:
        """Activate or deactivate another staff account."""
        if target_id == actor.id:
            raise ForbiddenError("You cannot deactivate your own account.")
        updated = self.staff_repo.update(target_id, {"is_active": is_active})
        self.audit.log(
            actor_id=actor.id,
            actor_email=actor.email,
            actor_role=actor.role.value,
            action="staff.status_change",
            target_type="staff",
            target_id=target_id,
            details=f"is_active={is_active}",
        )
        return updated

    def list_staff(self) -> list[dict]:
        """Return safe staff summaries excluding password hashes."""
        return [
            {
                "id": s.id,
                "full_name": s.full_name,
                "email": s.email,
                "role": s.role.value,
                "is_active": s.is_active,
                "created_at": s.created_at.isoformat(),
            }
            for s in self.staff_repo.list_all()
        ]
