"""Payment transaction and refund domain models (stored in data/payments/records.json)."""

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.order import PaymentMethod, PaymentStatus
from app.storage.repositories.base import BaseEntity


class RefundRecord(BaseModel):
    """Refund tracking entry attached to a payment transaction."""

    amount_pkr: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=300)
    processed_by: str
    processed_at: datetime


class PaymentTransaction(BaseEntity):
    """Server-side payment record for an order (never stores card numbers or CVV)."""

    order_id: str
    order_number: str
    customer_id: str | None = None
    amount_pkr: int = Field(gt=0)
    currency: str = "PKR"
    method: PaymentMethod
    status: PaymentStatus = PaymentStatus.UNPAID
    provider: str = "internal"
    reference: str | None = None
    verified_by: str | None = None
    verified_at: datetime | None = None
    notes: str | None = None
    refund: RefundRecord | None = None
