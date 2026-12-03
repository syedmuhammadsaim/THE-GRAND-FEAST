"""Delivery area configuration domain model."""

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class DeliveryArea(BaseEntity):
    """Configured delivery zone with PKR charge, min order, and ETA."""

    name: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=2, max_length=80)
    delivery_charge_pkr: int = Field(ge=0)
    min_order_pkr: int = Field(default=0, ge=0)
    estimated_minutes: int = Field(default=40, ge=10, le=180)
    is_available: bool = True
