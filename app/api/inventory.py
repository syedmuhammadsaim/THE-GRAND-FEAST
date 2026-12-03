"""Inventory management API endpoints (/api/inventory)."""

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.core.permissions import UserRole
from app.dependencies import get_audit_service, get_inventory_service, require_staff_roles
from app.models.staff import StaffUser
from app.services.audit_service import AuditService
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

INVENTORY_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)


class StockAdjustRequest(BaseModel):
    delta: int
    reason: str = Field(min_length=2, max_length=250)


class IngredientCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    unit: str = Field(default="kg", max_length=20)
    quantity: float = Field(default=0.0, ge=0.0)
    low_stock_threshold: float = Field(default=5.0, ge=0.0)


class IngredientAdjustRequest(BaseModel):
    delta: float


@router.get("/alerts")
async def get_low_stock_alerts(
    _staff: StaffUser = Depends(
        require_staff_roles(*INVENTORY_ROLES, UserRole.KITCHEN_STAFF)
    ),
    service: InventoryService = Depends(get_inventory_service),
) -> dict:
    return {"success": True, **service.get_low_stock_alerts()}


@router.post("/products/{product_id}/adjust")
async def adjust_product_stock(
    product_id: str,
    payload: StockAdjustRequest,
    staff: StaffUser = Depends(require_staff_roles(*INVENTORY_ROLES)),
    service: InventoryService = Depends(get_inventory_service),
    audit: AuditService = Depends(get_audit_service),
) -> dict:
    product, adj = service.adjust_product_stock(
        product_id, payload.delta, payload.reason, actor=staff.id
    )
    audit.log(
        actor_id=staff.id,
        actor_email=staff.email,
        actor_role=staff.role.value,
        action="inventory.stock_adjust",
        target_type="product",
        target_id=product_id,
        details=f"delta={payload.delta}, new_qty={product.stock_quantity}",
    )
    return {
        "success": True,
        "product_stock": product.stock_quantity,
        "adjustment": adj.model_dump(mode="json"),
    }


@router.get("/adjustments")
async def list_stock_adjustments(
    product_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _staff: StaffUser = Depends(require_staff_roles(*INVENTORY_ROLES)),
    service: InventoryService = Depends(get_inventory_service),
) -> dict:
    res = service.list_adjustments(product_id=product_id, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [a.model_dump(mode="json") for a in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.get("/ingredients")
async def list_ingredients(
    _staff: StaffUser = Depends(
        require_staff_roles(*INVENTORY_ROLES, UserRole.KITCHEN_STAFF)
    ),
    service: InventoryService = Depends(get_inventory_service),
) -> dict:
    return {
        "success": True,
        "items": [i.model_dump(mode="json") for i in service.list_ingredients()],
    }


@router.post("/ingredients", status_code=status.HTTP_201_CREATED)
async def create_ingredient(
    payload: IngredientCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*INVENTORY_ROLES)),
    service: InventoryService = Depends(get_inventory_service),
) -> dict:
    created = service.create_ingredient(
        payload.name, payload.unit, payload.quantity, payload.low_stock_threshold
    )
    return {"success": True, "item": created.model_dump(mode="json")}


@router.post("/ingredients/{ingredient_id}/adjust")
async def adjust_ingredient(
    ingredient_id: str,
    payload: IngredientAdjustRequest,
    _staff: StaffUser = Depends(require_staff_roles(*INVENTORY_ROLES, UserRole.KITCHEN_STAFF)),
    service: InventoryService = Depends(get_inventory_service),
) -> dict:
    updated = service.adjust_ingredient(ingredient_id, payload.delta)
    return {"success": True, "item": updated.model_dump(mode="json")}
