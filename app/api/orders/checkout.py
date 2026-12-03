"""Checkout API endpoints (/api/checkout)."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.orders.cart import resolve_cart_token
from app.config import Settings
from app.dependencies import (
    get_app_settings,
    get_checkout_service,
    get_optional_customer,
)
from app.models.customer import Customer
from app.schemas.order import CheckoutSubmitRequest
from app.services.checkout_service import CheckoutService

router = APIRouter(prefix="/api/checkout", tags=["Checkout"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def submit_checkout(
    payload: CheckoutSubmitRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    customer: Customer | None = Depends(get_optional_customer),
    checkout_service: CheckoutService = Depends(get_checkout_service),
) -> dict:
    """Validate cart server-side, reserve stock, and create a persistent order."""
    token = resolve_cart_token(request, response, settings)
    order, is_duplicate = checkout_service.place_order(
        token, payload, customer_id=customer.id if customer else None
    )
    whatsapp_url = checkout_service.build_whatsapp_order_url(order)
    return {
        "success": True,
        "duplicate": is_duplicate,
        "order": order.model_dump(mode="json"),
        "whatsapp_url": whatsapp_url,
    }
