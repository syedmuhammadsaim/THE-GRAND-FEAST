"""Domain models for server-side shopping carts and restaurant orders."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.storage.repositories.base import BaseEntity


class OrderStatus(StrEnum):
    """Controlled order lifecycle statuses."""

    PENDING = "pending"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    READY_FOR_PICKUP = "ready_for_pickup"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class PaymentMethod(StrEnum):
    """Supported payment methods."""

    CASH_ON_DELIVERY = "cash_on_delivery"
    MANUAL_BANK_TRANSFER = "manual_bank_transfer"
    ONLINE_GATEWAY = "online_gateway"


class PaymentStatus(StrEnum):
    """Payment verification statuses."""

    UNPAID = "unpaid"
    PENDING_VERIFICATION = "pending_verification"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


class CartItem(BaseModel):
    """Item stored inside a server-side shopping cart."""

    product_id: str
    product_name: str
    quantity: int = Field(ge=1, le=50)
    unit_price_pkr: int = Field(ge=0)
    line_total_pkr: int = Field(ge=0)
    image_url: str | None = None


class Cart(BaseEntity):
    """Server-side JSON-persisted shopping cart."""

    cart_token: str
    customer_id: str | None = None
    items: list[CartItem] = Field(default_factory=list)
    coupon_code: str | None = None
    subtotal_pkr: int = 0
    discount_pkr: int = 0
    delivery_charge_pkr: int = 0
    tax_pkr: int = 0
    total_pkr: int = 0


class OrderItem(BaseModel):
    """Immutable snapshot of a purchased product on an order."""

    product_id: str
    product_name: str
    quantity: int = Field(ge=1)
    unit_price_pkr: int = Field(ge=0)
    line_total_pkr: int = Field(ge=0)


class OrderStatusHistoryEntry(BaseModel):
    """Audit trail entry for order status changes."""

    status: OrderStatus
    changed_by: str
    note: str = ""
    timestamp: datetime


class Order(BaseEntity):
    """Persistent customer order stored in data/orders/records.json."""

    order_number: str
    idempotency_key: str
    customer_id: str | None = None
    customer_name: str
    customer_phone: str
    customer_email: str
    delivery_address: str
    city: str
    area: str = ""
    delivery_instructions: str | None = None
    order_notes: str | None = None
    items: list[OrderItem]
    coupon_code: str | None = None
    subtotal_pkr: int
    discount_pkr: int = 0
    delivery_charge_pkr: int = 0
    tax_pkr: int = 0
    total_pkr: int
    payment_method: PaymentMethod = PaymentMethod.CASH_ON_DELIVERY
    payment_status: PaymentStatus = PaymentStatus.UNPAID
    payment_reference: str | None = None
    order_status: OrderStatus = OrderStatus.PENDING
    assigned_delivery_staff_id: str | None = None
    is_priority: bool = False
    estimated_prep_minutes: int = 25
    status_history: list[OrderStatusHistoryEntry] = Field(default_factory=list)
