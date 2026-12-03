"""Customer-facing HTML authentication & account pages with CSRF protection."""

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError as PydanticValidationError

from app.api.customer.routes import clear_session_cookie, set_session_cookie
from app.config import Settings
from app.core.exceptions import AppError
from app.core.security import generate_csrf_token, verify_csrf_token
from app.dependencies import (
    get_app_settings,
    get_customer_auth_service,
    get_optional_customer,
    get_order_service,
)
from app.models.customer import Customer
from app.schemas.customer import (
    AddressCreateRequest,
    ChangePasswordRequest,
    CustomerLoginRequest,
    CustomerProfileUpdateRequest,
    CustomerRegisterRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.services.customer_auth_service import CustomerAuthService
from app.services.order_service import OrderService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/account", include_in_schema=False)


def _web_ctx(
    request: Request,
    settings: Settings,
    page_title: str,
    customer: Customer | None = None,
    **extra: object,
) -> dict:
    return {
        "request": request,
        "active_page": "account",
        "page_title": f"{page_title} | THE GRAND FEAST",
        "csrf_token": generate_csrf_token(settings.secret_key),
        "current_customer": customer,
        **extra,
    }


def _require_csrf(csrf_token: str, settings: Settings) -> None:
    if not verify_csrf_token(csrf_token, settings.secret_key):
        raise AppError(
            message="Your form session expired. Please refresh and try again.",
            status_code=403,
            code="INVALID_CSRF_TOKEN",
        )


@router.get("/login", response_class=HTMLResponse, response_model=None)
async def login_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse | RedirectResponse:
    if customer is not None:
        return RedirectResponse(url="/account", status_code=303)
    return templates.TemplateResponse(
        request, "customer/login.html", _web_ctx(request, settings, "Customer Login")
    )


@router.post("/login", response_model=None)
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    try:
        _require_csrf(csrf_token, settings)
        payload = CustomerLoginRequest(email=email, password=password)
        client_ip = request.client.host if request.client else "unknown"
        _, raw_token = auth_service.login(
            payload, client_ip=client_ip, user_agent=request.headers.get("user-agent")
        )
        redirect = RedirectResponse(url="/account", status_code=303)
        set_session_cookie(redirect, raw_token, settings)
        return redirect
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Invalid login details."
        return templates.TemplateResponse(
            request,
            "customer/login.html",
            _web_ctx(request, settings, "Customer Login", error_message=msg, email_value=email),
            status_code=400,
        )


@router.get("/register", response_class=HTMLResponse, response_model=None)
async def register_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
) -> HTMLResponse | RedirectResponse:
    if customer is not None:
        return RedirectResponse(url="/account", status_code=303)
    return templates.TemplateResponse(
        request, "customer/register.html", _web_ctx(request, settings, "Create Account")
    )


@router.post("/register", response_model=None)
async def register_submit(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    try:
        _require_csrf(csrf_token, settings)
        payload = CustomerRegisterRequest(
            full_name=full_name, email=email, phone=phone, password=password
        )
        auth_service.register(payload)
        return templates.TemplateResponse(
            request,
            "customer/login.html",
            _web_ctx(
                request,
                settings,
                "Customer Login",
                success_message="Account created successfully. Please log in.",
                email_value=email,
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else str(exc)
        return templates.TemplateResponse(
            request,
            "customer/register.html",
            _web_ctx(
                request,
                settings,
                "Create Account",
                error_message=msg,
                form_data={"full_name": full_name, "email": email, "phone": phone},
            ),
            status_code=400,
        )


@router.post("/logout")
async def logout_submit(
    request: Request,
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> RedirectResponse:
    _require_csrf(csrf_token, settings)
    raw_token = request.cookies.get(settings.session_cookie_name)
    auth_service.logout(raw_token)
    redirect = RedirectResponse(url="/account/login", status_code=303)
    clear_session_cookie(redirect, settings)
    return redirect


@router.get("/forgot-password", response_class=HTMLResponse)
async def forgot_password_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "customer/forgot_password.html",
        _web_ctx(request, settings, "Forgot Password"),
    )


@router.post("/forgot-password", response_class=HTMLResponse)
async def forgot_password_submit(
    request: Request,
    email: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse:
    try:
        _require_csrf(csrf_token, settings)
        payload = ForgotPasswordRequest(email=email)
        client_ip = request.client.host if request.client else "unknown"
        auth_service.request_password_reset(payload.email, client_ip=client_ip)
        return templates.TemplateResponse(
            request,
            "customer/forgot_password.html",
            _web_ctx(
                request,
                settings,
                "Forgot Password",
                success_message=(
                    "If an account exists for that email, password reset instructions "
                    "have been prepared."
                ),
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Please enter a valid email address."
        return templates.TemplateResponse(
            request,
            "customer/forgot_password.html",
            _web_ctx(request, settings, "Forgot Password", error_message=msg),
            status_code=400,
        )


@router.get("/reset-password", response_class=HTMLResponse)
async def reset_password_page(
    request: Request,
    token: str = "",
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "customer/reset_password.html",
        _web_ctx(request, settings, "Reset Password", token_value=token),
    )


@router.post("/reset-password", response_class=HTMLResponse)
async def reset_password_submit(
    request: Request,
    token: str = Form(...),
    new_password: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse:
    try:
        _require_csrf(csrf_token, settings)
        payload = ResetPasswordRequest(token=token, new_password=new_password)
        auth_service.reset_password(payload.token, payload.new_password)
        return templates.TemplateResponse(
            request,
            "customer/login.html",
            _web_ctx(
                request,
                settings,
                "Customer Login",
                success_message="Password reset complete. You may now log in.",
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Invalid reset token or password."
        return templates.TemplateResponse(
            request,
            "customer/reset_password.html",
            _web_ctx(
                request, settings, "Reset Password", error_message=msg, token_value=token
            ),
            status_code=400,
        )


@router.get("", response_class=HTMLResponse, response_model=None)
async def account_dashboard(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    order_service: OrderService = Depends(get_order_service),
) -> HTMLResponse | RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    orders = order_service.list_orders(customer_id=customer.id, page=1, page_size=20).items
    return templates.TemplateResponse(
        request,
        "customer/account.html",
        _web_ctx(request, settings, "My Account", customer=customer, customer_orders=orders),
    )


@router.post("/profile", response_model=None)
async def account_update_profile(
    request: Request,
    full_name: str = Form(...),
    phone: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    try:
        _require_csrf(csrf_token, settings)
        updated = auth_service.update_profile(
            customer.id, CustomerProfileUpdateRequest(full_name=full_name, phone=phone)
        )
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(
                request,
                settings,
                "My Account",
                customer=updated,
                success_message="Profile updated successfully.",
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Invalid profile input."
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(request, settings, "My Account", customer=customer, error_message=msg),
            status_code=400,
        )


@router.post("/change-password", response_model=None)
async def account_change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    try:
        _require_csrf(csrf_token, settings)
        payload = ChangePasswordRequest(
            current_password=current_password, new_password=new_password
        )
        updated = auth_service.change_password(
            customer.id, payload.current_password, payload.new_password
        )
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(
                request,
                settings,
                "My Account",
                customer=updated,
                success_message="Password changed successfully.",
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Unable to update password."
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(request, settings, "My Account", customer=customer, error_message=msg),
            status_code=400,
        )


@router.post("/addresses", response_model=None)
async def account_add_address(
    request: Request,
    label: str = Form(...),
    street_address: str = Form(...),
    area: str = Form(...),
    city: str = Form(...),
    delivery_notes: str = Form(""),
    is_default: bool = Form(False),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    try:
        _require_csrf(csrf_token, settings)
        payload = AddressCreateRequest(
            label=label,
            street_address=street_address,
            area=area,
            city=city,
            delivery_notes=delivery_notes or None,
            is_default=is_default,
        )
        updated = auth_service.add_address(customer.id, payload)
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(
                request,
                settings,
                "My Account",
                customer=updated,
                success_message="Delivery address saved.",
            ),
        )
    except (AppError, PydanticValidationError, ValueError) as exc:
        msg = exc.message if isinstance(exc, AppError) else "Invalid address details."
        return templates.TemplateResponse(
            request,
            "customer/account.html",
            _web_ctx(request, settings, "My Account", customer=customer, error_message=msg),
            status_code=400,
        )


@router.post("/addresses/{address_id}/default", response_model=None)
async def account_default_address(
    address_id: str,
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    _require_csrf(csrf_token, settings)
    auth_service.set_default_address(customer.id, address_id)
    return RedirectResponse(url="/account", status_code=303)


@router.post("/addresses/{address_id}/delete", response_model=None)
async def account_delete_address(
    address_id: str,
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    auth_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> RedirectResponse:
    if customer is None:
        return RedirectResponse(url="/account/login", status_code=303)
    _require_csrf(csrf_token, settings)
    auth_service.delete_address(customer.id, address_id)
    return RedirectResponse(url="/account", status_code=303)
