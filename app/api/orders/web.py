"""Browser web pages for shopping cart and checkout."""

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.api.orders.cart import CART_COOKIE_NAME
from app.config import Settings
from app.core.security import generate_secure_token
from app.dependencies import get_app_settings, get_cart_service, get_optional_customer
from app.models.customer import Customer
from app.services.cart_service import CartService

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
