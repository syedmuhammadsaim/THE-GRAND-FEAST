"""Pydantic v2 request and response schemas for categories, products, deals, and coupons."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.catalog import DealType, DiscountType


class CategoryCreateRequest(BaseModel):
    """Create a menu category."""

    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=400)
    image_url: str | None = None
    display_order: int = 0
    is_active: bool = True


class CategoryUpdateRequest(BaseModel):
    """Update a menu category."""

    name: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=400)
    image_url: str | None = None
    display_order: int | None = None
    is_active: bool | None = None


class ProductCreateRequest(BaseModel):
    """Create a food product (prices in PKR)."""

    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    category_id: str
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


class ProductUpdateRequest(BaseModel):
    """Update a food product."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    category_id: str | None = None
    image_url: str | None = None
    regular_price_pkr: int | None = Field(default=None, gt=0)
    discounted_price_pkr: int | None = Field(default=None, gt=0)
    is_available: bool | None = None
    prep_time_minutes: int | None = Field(default=None, ge=1, le=240)
    ingredients: list[str] | None = None
    allergens: list[str] | None = None
    is_vegetarian: bool | None = None
    is_featured: bool | None = None
    is_best_seller: bool | None = None
    stock_quantity: int | None = Field(default=None, ge=0)
    low_stock_threshold: int | None = Field(default=None, ge=0)


class DealCreateRequest(BaseModel):
    """Create a promotional deal."""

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


class CouponCreateRequest(BaseModel):
    """Create a server-validated coupon code."""

    code: str = Field(min_length=3, max_length=40)
    description: str = Field(default="", max_length=300)
    discount_type: DiscountType = DiscountType.PERCENTAGE
    discount_value: int = Field(gt=0)
    min_order_pkr: int = Field(default=0, ge=0)
    max_discount_pkr: int | None = Field(default=None, gt=0)
    usage_limit: int = Field(default=100, ge=1)
    starts_at: datetime | None = None
    expires_at: datetime | None = None
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        return v.strip().upper()


class CouponValidateRequest(BaseModel):
    """Validate a coupon against a subtotal in PKR."""

    code: str = Field(min_length=1, max_length=40)
    subtotal_pkr: int = Field(ge=0)
