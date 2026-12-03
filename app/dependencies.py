"""Shared FastAPI dependencies for settings, storage, customer auth, and staff RBAC."""

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.permissions import UserRole
from app.core.security import hash_token
from app.models.customer import Customer
from app.models.staff import StaffSession, StaffUser
from app.services.audit_service import AuditService
from app.services.cart_service import CartService
from app.services.catalog_service import CatalogService
from app.services.checkout_service import CheckoutService
from app.services.content_service import ContentService
from app.services.customer_auth_service import CustomerAuthService
from app.services.delivery_service import DeliveryService
from app.services.inventory_service import InventoryService
from app.services.kitchen_service import KitchenService
from app.services.notification_service import NotificationService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.reporting_service import ReportingService
from app.services.staff_auth_service import StaffAuthService
from app.services.upload_service import UploadService
from app.storage.json_store import JsonStore
from app.storage.registry import StorageManager
from app.storage.repositories.base import JsonRepository

STAFF_SESSION_COOKIE = "tgf_staff_session"


def get_app_settings(request: Request) -> Settings:
    """Provide application settings bound to the current FastAPI app instance."""
    return getattr(request.app.state, "settings", None) or get_settings()


def get_storage_manager(settings: Settings = Depends(get_app_settings)) -> StorageManager:
    """Provide StorageManager bound to the configured JSON data path."""
    return StorageManager(settings.data_path)


def get_customer_auth_service(
    settings: Settings = Depends(get_app_settings),
) -> CustomerAuthService:
    """Provide CustomerAuthService bound to the configured JSON data path."""
    return CustomerAuthService(settings)


def get_catalog_service(settings: Settings = Depends(get_app_settings)) -> CatalogService:
    """Provide CatalogService bound to the configured JSON data path."""
    return CatalogService(settings)


def get_content_service(settings: Settings = Depends(get_app_settings)) -> ContentService:
    """Provide ContentService bound to the configured JSON data path."""
    return ContentService(settings)


def get_upload_service(settings: Settings = Depends(get_app_settings)) -> UploadService:
    """Provide UploadService bound to the configured upload directory."""
    return UploadService(settings)


def get_cart_service(settings: Settings = Depends(get_app_settings)) -> CartService:
    """Provide CartService bound to the configured JSON data path."""
    return CartService(settings)


def get_checkout_service(settings: Settings = Depends(get_app_settings)) -> CheckoutService:
    """Provide CheckoutService bound to the configured JSON data path."""
    return CheckoutService(settings)


def get_order_service(settings: Settings = Depends(get_app_settings)) -> OrderService:
    """Provide OrderService bound to the configured JSON data path."""
    return OrderService(settings)


def get_payment_service(settings: Settings = Depends(get_app_settings)) -> PaymentService:
    """Provide PaymentService bound to the configured JSON data path."""
    return PaymentService(settings)


def get_staff_auth_service(settings: Settings = Depends(get_app_settings)) -> StaffAuthService:
    """Provide StaffAuthService bound to the configured JSON data path."""
    return StaffAuthService(settings)


def get_audit_service(settings: Settings = Depends(get_app_settings)) -> AuditService:
    """Provide AuditService bound to the configured JSON data path."""
    return AuditService(settings)


def get_inventory_service(settings: Settings = Depends(get_app_settings)) -> InventoryService:
    """Provide InventoryService bound to the configured JSON data path."""
    return InventoryService(settings)


def get_kitchen_service(settings: Settings = Depends(get_app_settings)) -> KitchenService:
    """Provide KitchenService bound to the configured JSON data path."""
    return KitchenService(settings)


def get_delivery_service(settings: Settings = Depends(get_app_settings)) -> DeliveryService:
    """Provide DeliveryService bound to the configured JSON data path."""
    return DeliveryService(settings)


def get_notification_service(
    settings: Settings = Depends(get_app_settings),
) -> NotificationService:
    """Provide NotificationService bound to the configured JSON data path."""
    return NotificationService(settings)


def get_reporting_service(settings: Settings = Depends(get_app_settings)) -> ReportingService:
    """Provide ReportingService bound to the configured JSON data path."""
    return ReportingService(settings)


def get_optional_customer(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> Customer | None:
    """Return authenticated customer from session cookie if valid, else None."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    return auth_service.get_customer_by_session(raw_token)


def get_current_customer(
    customer: Customer | None = Depends(get_optional_customer),
) -> Customer:
    """Require an authenticated customer session."""
    if customer is None:
        raise UnauthorizedError("Please log in to continue.")
    return customer


def get_optional_staff(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> StaffUser | None:
    """Resolve authenticated staff member from staff session cookie if valid."""
    raw_token = request.cookies.get(STAFF_SESSION_COOKIE)
    if not raw_token:
        return None
    staff_dir = settings.data_path / "staff"
    session_repo = JsonRepository(
        JsonStore(staff_dir, "staff_sessions", filename="sessions.json"),
        StaffSession,
        id_prefix="stfs",
    )
    staff_repo = JsonRepository(
        JsonStore(staff_dir, "staff", filename="records.json"),
        StaffUser,
        id_prefix="stf",
    )
    target_hash = hash_token(raw_token)
    now = datetime.now(UTC)
    for sess in session_repo.list_all():
        if sess.token_hash == target_hash:
            if sess.is_revoked or sess.expires_at <= now:
                return None
            staff = staff_repo.get_by_id(sess.staff_id)
            if staff is None or not staff.is_active:
                return None
            return staff
    return None


def require_staff_roles(*allowed_roles: UserRole) -> Callable[..., StaffUser]:
    """Dependency factory enforcing staff authentication and role authorization."""

    def _checker(staff: StaffUser | None = Depends(get_optional_staff)) -> StaffUser:
        if staff is None:
            raise UnauthorizedError("Staff authentication required.")
        if allowed_roles and staff.role not in allowed_roles:
            raise ForbiddenError("Insufficient permissions for this operation.")
        return staff

    return _checker
