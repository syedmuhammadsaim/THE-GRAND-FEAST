"""Pydantic v2 request schemas for cart and checkout operations."""

from pydantic import BaseModel, Field

from app.models.order import PaymentMethod


class CartAddItemRequest(BaseModel):
    """Add a product to the shopping cart (price is NEVER accepted from client)."""

    product_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class CartUpdateQuantityRequest(BaseModel):
    """Update item quantity (0 removes the item)."""

    product_id: str
    quantity: int = Field(ge=0, le=50)


class CartApplyCouponRequest(BaseModel):
    """Apply a coupon code to the cart."""

    code: str = Field(min_length=1, max_length=40)


class CheckoutSubmitRequest(BaseModel):
    """Checkout submission payload (totals/prices are recalculated on the server)."""

    full_name: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=7, max_length=25)
    email: str = Field(min_length=5, max_length=160)
    delivery_address: str = Field(min_length=5, max_length=300)
    city: str = Field(min_length=2, max_length=80)
    area: str = Field(default="", max_length=80)
    delivery_instructions: str | None = Field(default=None, max_length=300)
    order_notes: str | None = Field(default=None, max_length=300)
    payment_method: PaymentMethod = PaymentMethod.CASH_ON_DELIVERY
    payment_reference: str | None = Field(default=None, max_length=120)
    idempotency_key: str = Field(min_length=8, max_length=80)
