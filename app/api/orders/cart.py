"""Shopping cart API endpoints (/api/cart)."""

from fastapi import APIRouter, Depends, Request, Response

from app.config import Settings
from app.core.security import generate_secure_token
from app.dependencies import get_app_settings, get_cart_service, get_optional_customer
from app.models.customer import Customer
from app.schemas.order import (
    CartAddItemRequest,
    CartApplyCouponRequest,
    CartUpdateQuantityRequest,
)
from app.services.cart_service import CartService

CART_COOKIE_NAME = "tgf_cart"

router = APIRouter(prefix="/api/cart", tags=["Cart"])


def resolve_cart_token(request: Request, response: Response, settings: Settings) -> str:
    """Get existing cart token from HttpOnly cookie or issue a new one."""
    token = request.cookies.get(CART_COOKIE_NAME)
    if not token:
        token = generate_secure_token(24)
        response.set_cookie(
            key=CART_COOKIE_NAME,
            value=token,
            max_age=7 * 24 * 3600,
            httponly=True,
            samesite="lax",
            secure=settings.app_env == "production",
            path="/",
        )
    return token


@router.get("")
async def get_cart(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.get_or_create_cart(
        token, customer_id=customer.id if customer else None
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}


@router.post("/items")
async def add_cart_item(
    payload: CartAddItemRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.add_item(
        token,
        payload.product_id,
        payload.quantity,
        customer_id=customer.id if customer else None,
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}


@router.patch("/items")
async def update_cart_item(
    payload: CartUpdateQuantityRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.update_quantity(
        token,
        payload.product_id,
        payload.quantity,
        customer_id=customer.id if customer else None,
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}


@router.delete("/items/{product_id}")
async def remove_cart_item(
    product_id: str,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.update_quantity(
        token, product_id, 0, customer_id=customer.id if customer else None
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}


@router.post("/coupon")
async def apply_cart_coupon(
    payload: CartApplyCouponRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.apply_coupon(
        token, payload.code, customer_id=customer.id if customer else None
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}


@router.delete("/coupon")
async def remove_cart_coupon(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    cart_service: CartService = Depends(get_cart_service),
) -> dict:
    token = resolve_cart_token(request, response, settings)
    cart = cart_service.remove_coupon(
        token, customer_id=customer.id if customer else None
    )
    return {"success": True, "cart": cart.model_dump(mode="json")}
