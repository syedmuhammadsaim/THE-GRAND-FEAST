"""Customer authentication, session, password-reset, and address management service."""

import logging
from datetime import UTC, datetime, timedelta

from fastapi import status

from app.config import Settings
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.core.security import (
    auth_rate_limiter,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.customer import (
    Customer,
    CustomerAddress,
    CustomerSession,
    PasswordResetToken,
)
from app.schemas.customer import (
    AddressCreateRequest,
    CustomerLoginRequest,
    CustomerProfileUpdateRequest,
    CustomerRegisterRequest,
)
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository

logger = logging.getLogger("the_grand_feast.customer_auth")


class CustomerAuthService:
    """Manages customer accounts, sessions, password resets, and delivery addresses."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        customers_dir = settings.data_path / "customers"
        self.customer_repo = JsonRepository(
            store=JsonStore(customers_dir, "customers", filename="records.json"),
            model_cls=Customer,
            id_prefix="cust",
        )
        self.session_repo = JsonRepository(
            store=JsonStore(customers_dir, "customer_sessions", filename="sessions.json"),
            model_cls=CustomerSession,
            id_prefix="sess",
        )
        self.reset_repo = JsonRepository(
            store=JsonStore(customers_dir, "password_resets", filename="password_resets.json"),
            model_cls=PasswordResetToken,
            id_prefix="rst",
        )

    def _find_by_email(self, email: str) -> Customer | None:
        normalized = email.strip().lower()
        for customer in self.customer_repo.list_all():
            if customer.email.lower() == normalized:
                return customer
        return None

    def register(self, payload: CustomerRegisterRequest) -> Customer:
        """Register a new customer account with PBKDF2-HMAC-SHA256 password hashing."""
        if self._find_by_email(payload.email) is not None:
            raise AppError(
                message="An account with this email address already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="EMAIL_ALREADY_EXISTS",
            )
        customer = Customer(
            id=generate_record_id("cust"),
            full_name=payload.full_name.strip(),
            email=payload.email,
            phone=payload.phone.strip(),
            password_hash=hash_password(payload.password),
        )
        return self.customer_repo.create(customer)

    def login(
        self,
        payload: CustomerLoginRequest,
        *,
        client_ip: str = "unknown",
        user_agent: str | None = None,
    ) -> tuple[Customer, str]:
        """Authenticate customer credentials and issue a server-side session token."""
        rate_key = f"login:{client_ip}:{payload.email}"
        auth_rate_limiter.check_and_record(rate_key, max_attempts=5, window_seconds=300)

        customer = self._find_by_email(payload.email)
        if customer is None or not verify_password(payload.password, customer.password_hash):
            raise UnauthorizedError("Invalid email or password.")

        if not customer.is_active:
            raise ForbiddenError("Your account has been deactivated. Please contact support.")

        auth_rate_limiter.reset(rate_key)

        raw_token = generate_secure_token(32)
        expires_at = datetime.now(UTC) + timedelta(minutes=self.settings.session_expire_minutes)
        session = CustomerSession(
            id=generate_record_id("sess"),
            customer_id=customer.id,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
            user_agent=user_agent[:200] if user_agent else None,
        )
        self.session_repo.create(session)
        return customer, raw_token

    def get_customer_by_session(self, raw_token: str | None) -> Customer | None:
        """Resolve an active, non-expired customer session from a cookie token."""
        if not raw_token:
            return None
        target_hash = hash_token(raw_token)
        now = datetime.now(UTC)
        for sess in self.session_repo.list_all():
            if sess.token_hash == target_hash:
                if sess.is_revoked or sess.expires_at <= now:
                    return None
                customer = self.customer_repo.get_by_id(sess.customer_id)
                if customer is None or not customer.is_active:
                    return None
                return customer
        return None

    def logout(self, raw_token: str | None) -> None:
        """Invalidate a customer session on logout."""
        if not raw_token:
            return
        target_hash = hash_token(raw_token)
        for sess in self.session_repo.list_all():
            if sess.token_hash == target_hash and not sess.is_revoked:
                self.session_repo.update(sess.id, {"is_revoked": True})

    def revoke_all_sessions(self, customer_id: str) -> None:
        """Revoke all active sessions for a customer (e.g. after password reset)."""
        for sess in self.session_repo.list_all():
            if sess.customer_id == customer_id and not sess.is_revoked:
                self.session_repo.update(sess.id, {"is_revoked": True})

    def update_profile(self, customer_id: str, payload: CustomerProfileUpdateRequest) -> Customer:
        """Update customer name and phone number."""
        return self.customer_repo.update(
            customer_id,
            {
                "full_name": payload.full_name.strip(),
                "phone": payload.phone.strip(),
            },
        )

    def change_password(
        self, customer_id: str, current_password: str, new_password: str
    ) -> Customer:
        """Verify current password and update to a new hashed password."""
        customer = self.customer_repo.get_or_raise(customer_id)
        if not verify_password(current_password, customer.password_hash):
            raise UnauthorizedError("Current password is incorrect.")
        if current_password == new_password:
            raise ValidationError("New password must be different from your current password.")
        return self.customer_repo.update(
            customer_id, {"password_hash": hash_password(new_password)}
        )

    def request_password_reset(self, email: str, *, client_ip: str = "unknown") -> str | None:
        """Create a time-limited password reset token if the customer exists.

        Returns the raw token only for configured email dispatch; callers must not
        expose it in unauthenticated HTTP responses.
        """
        rate_key = f"reset:{client_ip}:{email}"
        auth_rate_limiter.check_and_record(rate_key, max_attempts=3, window_seconds=600)

        customer = self._find_by_email(email)
        if customer is None or not customer.is_active:
            return None

        raw_token = generate_secure_token(32)
        reset_record = PasswordResetToken(
            id=generate_record_id("rst"),
            customer_id=customer.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
        self.reset_repo.create(reset_record)
        logger.info("Password reset token generated for customer_id=%s", customer.id)
        return raw_token

    def reset_password(self, raw_token: str, new_password: str) -> None:
        """Validate a password reset token, update password, and revoke active sessions."""
        target_hash = hash_token(raw_token)
        now = datetime.now(UTC)
        matched: PasswordResetToken | None = None
        for rec in self.reset_repo.list_all():
            if rec.token_hash == target_hash:
                matched = rec
                break

        if matched is None or matched.used or matched.expires_at <= now:
            raise ValidationError("Password reset token is invalid or has expired.")

        self.customer_repo.update(
            matched.customer_id, {"password_hash": hash_password(new_password)}
        )
        self.reset_repo.update(matched.id, {"used": True})
        self.revoke_all_sessions(matched.customer_id)

    def add_address(self, customer_id: str, payload: AddressCreateRequest) -> Customer:
        """Add a delivery address to a customer's saved addresses."""
        def _mutator(customer: Customer) -> Customer:
            addresses = list(customer.addresses)
            should_be_default = payload.is_default or len(addresses) == 0
            if should_be_default:
                addresses = [a.model_copy(update={"is_default": False}) for a in addresses]
            new_addr = CustomerAddress(
                id=generate_record_id("addr"),
                label=payload.label.strip(),
                street_address=payload.street_address.strip(),
                area=payload.area.strip(),
                city=payload.city.strip(),
                delivery_notes=payload.delivery_notes.strip() if payload.delivery_notes else None,
                is_default=should_be_default,
            )
            addresses.append(new_addr)
            return customer.model_copy(update={"addresses": addresses})

        return self.customer_repo.update(customer_id, _mutator)

    def set_default_address(self, customer_id: str, address_id: str) -> Customer:
        """Set one of the customer's saved addresses as default."""
        def _mutator(customer: Customer) -> Customer:
            if not any(a.id == address_id for a in customer.addresses):
                raise NotFoundError("Delivery address not found.")
            updated = [
                a.model_copy(update={"is_default": a.id == address_id})
                for a in customer.addresses
            ]
            return customer.model_copy(update={"addresses": updated})

        return self.customer_repo.update(customer_id, _mutator)

    def delete_address(self, customer_id: str, address_id: str) -> Customer:
        """Remove a saved delivery address from the customer's profile."""
        def _mutator(customer: Customer) -> Customer:
            remaining = [a for a in customer.addresses if a.id != address_id]
            if len(remaining) == len(customer.addresses):
                raise NotFoundError("Delivery address not found.")
            if remaining and not any(a.is_default for a in remaining):
                remaining[0] = remaining[0].model_copy(update={"is_default": True})
            return customer.model_copy(update={"addresses": remaining})

        return self.customer_repo.update(customer_id, _mutator)
