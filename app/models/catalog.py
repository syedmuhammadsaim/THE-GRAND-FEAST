"""Domain models for categories, products, deals, and coupons."""

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from app.storage.repositories.base import BaseEntity


class DiscountType(StrEnum):
    """Supported discount types for deals and coupons."""

    PERCENTAGE = "percentage"
    FIXED = "fixed"


class DealType(StrEnum):
    """Supported deal classifications."""

    DAILY = "daily"
    WEEKLY = "weekly"
    FAMILY = "family"
    COMBO = "combo"


class Category(BaseEntity):
    """Menu category persisted in JSON storage."""

    name: str = Field(min_length=2, max_length=80)
    slug: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=400)
    image_url: str | None = None
    display_order: int = 0
    is_active: bool = True


class Product(BaseEntity):
    """Food product persisted in JSON storage (all prices in PKR)."""

    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=1000)
    category_id: str
    category_name: str
    image_url: str | None = None
    regular_price_pkr: int = Field(gt=0)
    discounted_price_pkr: int | None = Field(default=None, gt=0)
    is_available: bool = True
    prep_time_minutes: int = Field(default=20, ge=1, le=240)
    ingredients: list[str] = Field(default_factory=list)
    allergens: list[str] = Field(default_factory=list)
    is_vegetarian: bool = False
    is_featured: bool = False
    is_best_seller: bool = False
    stock_quantity: int = Field(default=50, ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)

    @property
    def effective_price_pkr(self) -> int:
        """Return discounted price when valid and lower than regular price."""
        if (
            self.discounted_price_pkr is not None
            and 0 < self.discounted_price_pkr < self.regular_price_pkr
        ):
            return self.discounted_price_pkr
        return self.regular_price_pkr


class Deal(BaseEntity):
    """Promotional food deal persisted in JSON storage."""

    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=600)
    deal_type: DealType = DealType.DAILY
    discount_type: DiscountType = DiscountType.PERCENTAGE
    discount_value: int = Field(gt=0)
    coupon_code: str | None = Field(default=None, max_length=40)
    min_order_pkr: int = Field(default=0, ge=0)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    is_active: bool = True


class Coupon(BaseEntity):
    """Server-validated promo coupon code persisted in JSON storage."""

    code: str = Field(min_length=3, max_length=40)
    description: str = Field(default="", max_length=300)
    discount_type: DiscountType = DiscountType.PERCENTAGE
    discount_value: int = Field(gt=0)
    min_order_pkr: int = Field(default=0, ge=0)
    max_discount_pkr: int | None = Field(default=None, gt=0)
    usage_limit: int = Field(default=100, ge=1)
    used_count: int = Field(default=0, ge=0)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    is_active: bool = True
