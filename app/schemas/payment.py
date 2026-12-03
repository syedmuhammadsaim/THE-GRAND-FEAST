"""Pydantic v2 request schemas for order status updates and payment operations."""

from pydantic import BaseModel, Field

from app.models.order import OrderStatus


class OrderStatusUpdateRequest(BaseModel):
    """Staff/Admin order status transition payload."""

    status: OrderStatus
    note: str = Field(default="", max_length=300)


class OrderCancelRequest(BaseModel):
    """Order cancellation payload."""

    reason: str = Field(default="Cancelled by request.", max_length=300)


class BankTransferSubmitRequest(BaseModel):
    """Customer bank transfer reference submission."""

    reference: str = Field(min_length=4, max_length=120)
    notes: str | None = Field(default=None, max_length=300)


class PaymentVerifyRequest(BaseModel):
    """Admin payment verification decision."""

    approved: bool
    notes: str | None = Field(default=None, max_length=300)


class PaymentRefundRequest(BaseModel):
    """Admin refund tracking payload."""

    amount_pkr: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=300)
