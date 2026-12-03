"""Browser web pages for shopping cart and checkout."""

from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.api.orders.cart import CART_COOKIE_NAME
from app.config import Settings
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.security import generate_secure_token
from app.dependencies import (
    get_app_settings,
    get_cart_service,
    get_optional_customer,
    get_optional_staff,
    get_order_service,
)
from app.models.customer import Customer
from app.models.staff import StaffUser
from app.services.cart_service import CartService
from app.services.order_service import OrderService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


@router.get("/cart", response_class=HTMLResponse)
async def cart_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> HTMLResponse:
    token = request.cookies.get(CART_COOKIE_NAME) or generate_secure_token(24)
    cart = cart_service.get_or_create_cart(
        token, customer_id=customer.id if customer else None
    )
    response = templates.TemplateResponse(
        request,
        "customer/cart.html",
        {
            "request": request,
            "active_page": "cart",
            "page_title": "Shopping Cart | THE GRAND FEAST",
            "current_customer": customer,
            "cart": cart,
        },
    )
    if CART_COOKIE_NAME not in request.cookies:
        response.set_cookie(
            key=CART_COOKIE_NAME,
            value=token,
            max_age=7 * 24 * 3600,
            httponly=True,
            samesite="lax",
            secure=settings.app_env == "production",
            path="/",
        )
    return response


@router.get("/checkout", response_class=HTMLResponse)
async def checkout_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> HTMLResponse:
    token = request.cookies.get(CART_COOKIE_NAME) or generate_secure_token(24)
    cart = cart_service.get_or_create_cart(
        token, customer_id=customer.id if customer else None
    )
    idempotency_key = generate_secure_token(18)
    response = templates.TemplateResponse(
        request,
        "customer/checkout.html",
        {
            "request": request,
            "active_page": "checkout",
            "page_title": "Checkout | THE GRAND FEAST",
            "current_customer": customer,
            "cart": cart,
            "idempotency_key": idempotency_key,
        },
    )
    if CART_COOKIE_NAME not in request.cookies:
        response.set_cookie(
            key=CART_COOKIE_NAME,
            value=token,
            max_age=7 * 24 * 3600,
            httponly=True,
            samesite="lax",
            secure=settings.app_env == "production",
            path="/",
        )
    return response


@router.get("/track", response_class=HTMLResponse)
async def track_order_page(
    request: Request,
    order_number: str | None = Query(default=None),
    phone: str | None = Query(default=None),
    customer: Customer | None = Depends(get_optional_customer),
    staff: StaffUser | None = Depends(get_optional_staff),
    order_service: OrderService = Depends(get_order_service),
) -> HTMLResponse:
    tracked_order = None
    error_message = None
    if order_number:
        try:
            order = order_service.get_by_order_number(order_number)
            is_owner = customer is not None and order.customer_id == customer.id
            is_staff = staff is not None
            phone_ok = phone is not None and phone.strip() == order.customer_phone.strip()
            if is_owner or is_staff or phone_ok:
                tracked_order = order
            else:
                error_message = "Please enter the matching phone number used on the order."
        except NotFoundError as exc:
            error_message = exc.message

    return templates.TemplateResponse(
        request,
        "customer/track_order.html",
        {
            "request": request,
            "active_page": "track",
            "page_title": "Track Order | THE GRAND FEAST",
            "current_customer": customer,
            "order_number_value": order_number or "",
            "phone_value": phone or "",
            "tracked_order": tracked_order,
            "error_message": error_message,
        },
    )


@router.get("/orders/{order_number}/invoice", response_class=HTMLResponse)
async def order_invoice_page(
    request: Request,
    order_number: str,
    phone: str | None = Query(default=None),
    customer: Customer | None = Depends(get_optional_customer),
    staff: StaffUser | None = Depends(get_optional_staff),
    order_service: OrderService = Depends(get_order_service),
) -> HTMLResponse:
    order = order_service.get_by_order_number(order_number)
    is_owner = customer is not None and order.customer_id == customer.id
    is_staff = staff is not None
    phone_ok = phone is not None and phone.strip() == order.customer_phone.strip()
    if not (is_owner or is_staff or phone_ok):
        raise ForbiddenError("You do not have permission to view this invoice.")

    invoice = order_service.build_invoice_data(order)
    return templates.TemplateResponse(
        request,
        "customer/invoice.html",
        {
            "request": request,
            "page_title": f"Invoice {invoice['invoice_number']} | THE GRAND FEAST",
            "current_customer": customer,
            **invoice,
        },
    )
