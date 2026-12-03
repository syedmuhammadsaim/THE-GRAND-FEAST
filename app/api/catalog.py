"""API endpoints for categories, products, deals, and coupons."""

from fastapi import APIRouter, Depends, Query, status

from app.core.permissions import UserRole
from app.dependencies import get_catalog_service, require_staff_roles
from app.models.staff import StaffUser
from app.schemas.catalog import (
    CategoryCreateRequest,
    CategoryUpdateRequest,
    CouponCreateRequest,
    CouponValidateRequest,
    DealCreateRequest,
    ProductCreateRequest,
    ProductUpdateRequest,
)
from app.services.catalog_service import CatalogService

router = APIRouter(prefix="/api", tags=["Catalog"])

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)


# --- Categories ---
@router.get("/categories")
async def list_categories(
    active_only: bool = True,
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    categories = service.list_categories(active_only=active_only)
    return {"success": True, "items": [c.model_dump(mode="json") for c in categories]}


@router.post("/categories", status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: CategoryCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    created = service.create_category(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.patch("/categories/{category_id}")
async def update_category(
    category_id: str,
    payload: CategoryUpdateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    updated = service.update_category(category_id, payload)
    return {"success": True, "item": updated.model_dump(mode="json")}


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    deleted = service.delete_category(category_id)
    return {"success": True, "deleted": deleted}


# --- Products ---
@router.get("/products")
async def list_products(
    q: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    max_price: int | None = Query(default=None, ge=0),
    available_only: bool = Query(default=False),
    featured_only: bool = Query(default=False),
    sort: str = Query(default="featured"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    result = service.list_products(
        search=q,
        category_id=category_id,
        category_name=category,
        max_price=max_price,
        available_only=available_only,
        featured_only=featured_only,
        sort_by=sort,
        page=page,
        page_size=page_size,
    )
    return {
        "success": True,
        "items": [p.model_dump(mode="json") for p in result.items],
        "total": result.total,
        "page": result.page,
        "page_size": result.page_size,
        "total_pages": result.total_pages,
    }


@router.get("/products/{product_id}")
async def get_product_detail(
    product_id: str,
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    product = service.get_product(product_id)
    related = service.get_related_products(product)
    return {
        "success": True,
        "item": product.model_dump(mode="json"),
        "related": [r.model_dump(mode="json") for r in related],
    }


@router.post("/products", status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    created = service.create_product(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.patch("/products/{product_id}")
async def update_product(
    product_id: str,
    payload: ProductUpdateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    updated = service.update_product(product_id, payload)
    return {"success": True, "item": updated.model_dump(mode="json")}


@router.delete("/products/{product_id}")
async def delete_product(
    product_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    deleted = service.delete_product(product_id)
    return {"success": True, "deleted": deleted}


# --- Deals ---
@router.get("/deals")
async def list_deals(
    active_only: bool = True,
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    deals = service.list_deals(active_only=active_only)
    return {"success": True, "items": [d.model_dump(mode="json") for d in deals]}


@router.post("/deals", status_code=status.HTTP_201_CREATED)
async def create_deal(
    payload: DealCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    created = service.create_deal(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.delete("/deals/{deal_id}")
async def delete_deal(
    deal_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    return {"success": True, "deleted": service.delete_deal(deal_id)}


# --- Coupons ---
@router.get("/coupons")
async def list_coupons(
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    return {"success": True, "items": [c.model_dump(mode="json") for c in service.list_coupons()]}


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
async def create_coupon(
    payload: CouponCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    created = service.create_coupon(payload)
    return {"success": True, "item": created.model_dump(mode="json")}


@router.post("/coupons/validate")
async def validate_coupon(
    payload: CouponValidateRequest,
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    result = service.validate_coupon(payload.code, payload.subtotal_pkr)
    return {"success": True, **result}


@router.delete("/coupons/{coupon_id}")
async def delete_coupon(
    coupon_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: CatalogService = Depends(get_catalog_service),
) -> dict:
    return {"success": True, "deleted": service.delete_coupon(coupon_id)}
