"""Customer authentication, profile, and address API endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.config import Settings
from app.dependencies import (
    get_app_settings,
    get_current_customer,
    get_customer_auth_service,
)
from app.models.customer import Customer
from app.schemas.customer import (
    AddressCreateRequest,
    ChangePasswordRequest,
    CustomerLoginRequest,
    CustomerProfileUpdateRequest,
    CustomerPublic,
    CustomerRegisterRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.customer_auth_service import CustomerAuthService

router = APIRouter(prefix="/api/customers", tags=["Customers"])


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    """Attach secure HttpOnly session cookie to response."""
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_expire_minutes * 60,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Clear the customer session cookie."""
    response.delete_cookie(key=settings.session_cookie_name, path="/")


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_customer(
    payload: CustomerRegisterRequest,
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Register a new customer account."""
    customer = auth_service.register(payload)
    return {
        "success": True,
        "message": "Account created successfully.",
        "customer": CustomerPublic.model_validate(customer).model_dump(mode="json"),
    }


@router.post("/login")
async def login_customer(
    payload: CustomerLoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Authenticate customer and set HttpOnly session cookie."""
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent")
    customer, raw_token = auth_service.login(
        payload, client_ip=client_ip, user_agent=user_agent
    )
    set_session_cookie(response, raw_token, settings)
    return {
        "success": True,
        "message": "Logged in successfully.",
        "customer": CustomerPublic.model_validate(customer).model_dump(mode="json"),
    }


@router.post("/logout")
async def logout_customer(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Invalidate session token and clear cookie."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    auth_service.logout(raw_token)
    clear_session_cookie(response, settings)
    return {"success": True, "message": "Logged out successfully."}


@router.get("/me", response_model=CustomerPublic)
async def get_profile(
    customer: Customer = Depends(get_current_customer),
) -> CustomerPublic:
    """Return authenticated customer profile without password hash."""
    return CustomerPublic.model_validate(customer)


@router.patch("/me")
async def update_profile(
    payload: CustomerProfileUpdateRequest,
    customer: Customer = Depends(get_current_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Update authenticated customer profile."""
    updated = auth_service.update_profile(customer.id, payload)
    return {
        "success": True,
        "customer": CustomerPublic.model_validate(updated).model_dump(mode="json"),
    }


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    customer: Customer = Depends(get_current_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Change authenticated customer password."""
    auth_service.change_password(
        customer.id, payload.current_password, payload.new_password
    )
    return {"success": True, "message": "Password updated successfully."}


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Initiate password reset without leaking account existence."""
    client_ip = request.client.host if request.client else "unknown"
    auth_service.request_password_reset(payload.email, client_ip=client_ip)
    return {
        "success": True,
        "message": (
            "If an account exists for that email, password reset instructions "
            "have been prepared."
        ),
    }


@router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Complete password reset using a valid reset token."""
    auth_service.reset_password(payload.token, payload.new_password)
    return {"success": True, "message": "Password has been reset successfully."}


@router.post("/addresses", status_code=status.HTTP_201_CREATED)
async def add_address(
    payload: AddressCreateRequest,
    customer: Customer = Depends(get_current_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Add a delivery address to the authenticated customer's profile."""
    updated = auth_service.add_address(customer.id, payload)
    return {
        "success": True,
        "addresses": [a.model_dump(mode="json") for a in updated.addresses],
    }


@router.post("/addresses/{address_id}/default")
async def set_default_address(
    address_id: str,
    customer: Customer = Depends(get_current_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Set a saved address as the default delivery address."""
    updated = auth_service.set_default_address(customer.id, address_id)
    return {
        "success": True,
        "addresses": [a.model_dump(mode="json") for a in updated.addresses],
    }


@router.delete("/addresses/{address_id}")
async def delete_address(
    address_id: str,
    customer: Customer = Depends(get_current_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    """Delete a saved delivery address."""
    updated = auth_service.delete_address(customer.id, address_id)
    return {
        "success": True,
        "addresses": [a.model_dump(mode="json") for a in updated.addresses],
    }
