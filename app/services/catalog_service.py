"""Catalog service for categories, products, deals, and server-validated coupons."""

import re
from datetime import UTC, datetime

from fastapi import status

from app.config import Settings
from app.core.exceptions import AppError, ValidationError
from app.models.catalog import Category, Coupon, Deal, DiscountType, Product
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryUpdateRequest,
    CouponCreateRequest,
    DealCreateRequest,
    ProductCreateRequest,
    ProductUpdateRequest,
)
from app.storage.json_store import generate_record_id
from app.storage.registry import StorageManager
from app.storage.repositories.base import PaginatedResult


def slugify(value: str) -> str:
    """Convert a title or name into a URL-safe lowercase slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "item"


class CatalogService:
    """Manages menu categories, food products, deals, and coupons in JSON storage."""

    def __init__(self, settings: Settings) -> None:
        manager = StorageManager(settings.data_path)
        self.category_repo = manager.get_repository("categories", Category, id_prefix="cat")
        self.product_repo = manager.get_repository("products", Product, id_prefix="prod")
        self.deal_repo = manager.get_repository("deals", Deal, id_prefix="deal")
        self.coupon_repo = manager.get_repository("coupons", Coupon, id_prefix="cpn")

    # --- Categories ---
    def create_category(self, payload: CategoryCreateRequest) -> Category:
        slug = slugify(payload.name)
        if any(c.slug == slug for c in self.category_repo.list_all()):
            raise AppError(
                "A category with this name already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_CATEGORY",
            )
        cat = Category(
            id=generate_record_id("cat"),
            name=payload.name.strip(),
            slug=slug,
            description=payload.description.strip(),
            image_url=payload.image_url,
            display_order=payload.display_order,
            is_active=payload.is_active,
        )
        return self.category_repo.create(cat)

    def list_categories(self, *, active_only: bool = True) -> list[Category]:
        items = self.category_repo.list_all()
        if active_only:
            items = [c for c in items if c.is_active]
        items.sort(key=lambda c: (c.display_order, c.name.lower()))
        return items

    def get_category(self, category_id: str) -> Category:
        return self.category_repo.get_or_raise(category_id)

    def update_category(self, category_id: str, payload: CategoryUpdateRequest) -> Category:
        updates = payload.model_dump(exclude_none=True)
        if "name" in updates:
            updates["name"] = updates["name"].strip()
            updates["slug"] = slugify(updates["name"])
        return self.category_repo.update(category_id, updates)

    def delete_category(self, category_id: str) -> bool:
        return self.category_repo.delete(category_id)

    # --- Products ---
    def create_product(self, payload: ProductCreateRequest) -> Product:
        category = self.category_repo.get_or_raise(payload.category_id)
        if (
            payload.discounted_price_pkr is not None
            and payload.discounted_price_pkr >= payload.regular_price_pkr
        ):
            raise ValidationError("Discounted price must be lower than regular price.")
        product = Product(
            id=generate_record_id("prod"),
            name=payload.name.strip(),
            slug=f"{slugify(payload.name)}-{generate_record_id('p')[-4:]}",
            description=payload.description.strip(),
            category_id=category.id,
            category_name=category.name,
            image_url=payload.image_url,
            regular_price_pkr=payload.regular_price_pkr,
            discounted_price_pkr=payload.discounted_price_pkr,
            is_available=payload.is_available,
            prep_time_minutes=payload.prep_time_minutes,
            ingredients=payload.ingredients,
            allergens=payload.allergens,
            is_vegetarian=payload.is_vegetarian,
            is_featured=payload.is_featured,
            is_best_seller=payload.is_best_seller,
            stock_quantity=payload.stock_quantity,
            low_stock_threshold=payload.low_stock_threshold,
        )
        return self.product_repo.create(product)

    def list_products(
        self,
        *,
        search: str | None = None,
        category_id: str | None = None,
        category_name: str | None = None,
        max_price: int | None = None,
        available_only: bool = False,
        featured_only: bool = False,
        sort_by: str = "featured",
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[Product]:
        def _predicate(p: Product) -> bool:
            if available_only and (not p.is_available or p.stock_quantity <= 0):
                return False
            if featured_only and not p.is_featured:
                return False
            if category_id and p.category_id != category_id:
                return False
            if category_name and p.category_name.lower() != category_name.strip().lower():
                return False
            if max_price is not None and p.effective_price_pkr > max_price:
                return False
            return True

        sort_key = None
        descending = False
        if sort_by == "price_asc":
            sort_key = lambda p: p.effective_price_pkr  # noqa: E731
        elif sort_by == "price_desc":
            sort_key = lambda p: p.effective_price_pkr  # noqa: E731
            descending = True
        elif sort_by == "name_asc":
            sort_key = lambda p: p.name.lower()  # noqa: E731
        else:
            sort_key = lambda p: (not p.is_featured, not p.is_best_seller, p.name.lower())  # noqa: E731

        return self.product_repo.query(
            predicate=_predicate,
            search=search,
            search_fields=("name", "description", "category_name"),
            sort_key=sort_key,
            descending=descending,
            page=page,
            page_size=page_size,
        )

    def get_product(self, product_id: str) -> Product:
        return self.product_repo.get_or_raise(product_id)

    def get_related_products(self, product: Product, limit: int = 4) -> list[Product]:
        return [
            p
            for p in self.product_repo.list_all()
            if p.id != product.id and p.category_id == product.category_id and p.is_available
        ][:limit]

    def update_product(self, product_id: str, payload: ProductUpdateRequest) -> Product:
        updates = payload.model_dump(exclude_none=True)
        if "category_id" in updates:
            category = self.category_repo.get_or_raise(updates["category_id"])
            updates["category_name"] = category.name
        if "name" in updates:
            updates["name"] = updates["name"].strip()
        current = self.product_repo.get_or_raise(product_id)
        reg_price = updates.get("regular_price_pkr", current.regular_price_pkr)
        disc_price = updates.get("discounted_price_pkr", current.discounted_price_pkr)
        if disc_price is not None and disc_price >= reg_price:
            raise ValidationError("Discounted price must be lower than regular price.")
        return self.product_repo.update(product_id, updates)

    def delete_product(self, product_id: str) -> bool:
        return self.product_repo.delete(product_id)

    # --- Deals ---
    def create_deal(self, payload: DealCreateRequest) -> Deal:
        deal = Deal(
            id=generate_record_id("deal"),
            title=payload.title.strip(),
            description=payload.description.strip(),
            deal_type=payload.deal_type,
            discount_type=payload.discount_type,
            discount_value=payload.discount_value,
            coupon_code=payload.coupon_code.strip().upper() if payload.coupon_code else None,
            min_order_pkr=payload.min_order_pkr,
            starts_at=payload.starts_at,
            expires_at=payload.expires_at,
            is_active=payload.is_active,
        )
        return self.deal_repo.create(deal)

    def list_deals(self, *, active_only: bool = True) -> list[Deal]:
        now = datetime.now(UTC)
        items = self.deal_repo.list_all()
        if not active_only:
            return items
        active: list[Deal] = []
        for d in items:
            if not d.is_active:
                continue
            if d.starts_at and d.starts_at > now:
                continue
            if d.expires_at and d.expires_at < now:
                continue
            active.append(d)
        return active

    def delete_deal(self, deal_id: str) -> bool:
        return self.deal_repo.delete(deal_id)

    # --- Coupons ---
    def create_coupon(self, payload: CouponCreateRequest) -> Coupon:
        code = payload.code.strip().upper()
        if any(c.code == code for c in self.coupon_repo.list_all()):
            raise AppError(
                f"Coupon '{code}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_COUPON",
            )
        if payload.discount_type == DiscountType.PERCENTAGE and payload.discount_value > 100:
            raise ValidationError("Percentage discount cannot exceed 100%.")
        coupon = Coupon(
            id=generate_record_id("cpn"),
            code=code,
            description=payload.description.strip(),
            discount_type=payload.discount_type,
            discount_value=payload.discount_value,
            min_order_pkr=payload.min_order_pkr,
            max_discount_pkr=payload.max_discount_pkr,
            usage_limit=payload.usage_limit,
            starts_at=payload.starts_at,
            expires_at=payload.expires_at,
            is_active=payload.is_active,
        )
        return self.coupon_repo.create(coupon)

    def list_coupons(self) -> list[Coupon]:
        return self.coupon_repo.list_all()

    def delete_coupon(self, coupon_id: str) -> bool:
        return self.coupon_repo.delete(coupon_id)

    def validate_coupon(self, code: str, subtotal_pkr: int) -> dict:
        """Validate a coupon server-side and compute the exact discount in PKR."""
        normalized = code.strip().upper()
        coupon = next((c for c in self.coupon_repo.list_all() if c.code == normalized), None)
        if coupon is None or not coupon.is_active:
            raise ValidationError("Coupon code is invalid or inactive.")

        now = datetime.now(UTC)
        if coupon.starts_at and coupon.starts_at > now:
            raise ValidationError("This coupon is not active yet.")
        if coupon.expires_at and coupon.expires_at < now:
            raise ValidationError("This coupon has expired.")
        if coupon.used_count >= coupon.usage_limit:
            raise ValidationError("This coupon has reached its usage limit.")
        if subtotal_pkr < coupon.min_order_pkr:
            raise ValidationError(
                f"Minimum order of PKR {coupon.min_order_pkr:,} is required for this coupon."
            )

        if coupon.discount_type == DiscountType.PERCENTAGE:
            discount = int((subtotal_pkr * coupon.discount_value) / 100)
            if coupon.max_discount_pkr is not None:
                discount = min(discount, coupon.max_discount_pkr)
        else:
            discount = coupon.discount_value

        discount = max(0, min(discount, subtotal_pkr))
        return {
            "valid": True,
            "coupon_id": coupon.id,
            "code": coupon.code,
            "discount_pkr": discount,
            "final_subtotal_pkr": subtotal_pkr - discount,
        }

    def increment_coupon_usage(self, code: str) -> None:
        """Atomically increment coupon usage count after a confirmed order."""
        normalized = code.strip().upper()
        coupon = next((c for c in self.coupon_repo.list_all() if c.code == normalized), None)
        if coupon is not None:
            self.coupon_repo.update(
                coupon.id, lambda c: c.model_copy(update={"used_count": c.used_count + 1})
            )
