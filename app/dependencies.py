"""Shared FastAPI dependencies."""

from fastapi import Depends, Request

from app.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.models.customer import Customer
from app.services.customer_auth_service import CustomerAuthService
from app.storage.registry import StorageManager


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
