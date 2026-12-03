"""Delivery areas, rider assignment, and rider status API endpoints (/api/delivery)."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.core.permissions import UserRole
from app.dependencies import get_delivery_service, require_staff_roles
from app.models.order import OrderStatus
from app.models.staff import StaffUser
from app.services.delivery_service import DeliveryService

router = APIRouter(prefix="/api/delivery", tags=["Delivery"])

ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)
DELIVERY_ROLES = (
    UserRole.DELIVERY_STAFF,
    UserRole.MANAGER,
    UserRole.ADMIN,
    UserRole.SUPER_ADMIN,
)


class DeliveryAreaCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=2, max_length=80)
    delivery_charge_pkr: int = Field(ge=0)
    min_order_pkr: int = Field(default=0, ge=0)
    estimated_minutes: int = Field(default=40, ge=10, le=180)
    is_available: bool = True


class AssignRiderRequest(BaseModel):
    rider_staff_id: str


class DeliveryStatusRequest(BaseModel):
    status: OrderStatus


# --- Delivery Areas ---
@router.get("/areas")
async def list_delivery_areas(
    available_only: bool = True,
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    areas = service.list_areas(available_only=available_only)
    return {"success": True, "items": [a.model_dump(mode="json") for a in areas]}


@router.post("/areas", status_code=status.HTTP_201_CREATED)
async def create_delivery_area(
    payload: DeliveryAreaCreateRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    created = service.create_area(**payload.model_dump())
    return {"success": True, "item": created.model_dump(mode="json")}


@router.delete("/areas/{area_id}")
async def delete_delivery_area(
    area_id: str,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    return {"success": True, "deleted": service.delete_area(area_id)}


# --- Rider Assignments & Deliveries ---
@router.post("/orders/{order_id}/assign")
async def assign_rider_to_order(
    order_id: str,
    payload: AssignRiderRequest,
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_ROLES)),
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    updated = service.assign_rider(order_id, payload.rider_staff_id)
    return {
        "success": True,
        "order_id": updated.id,
        "assigned_delivery_staff_id": updated.assigned_delivery_staff_id,
    }


@router.get("/assigned")
async def list_my_assigned_deliveries(
    staff: StaffUser = Depends(require_staff_roles(*DELIVERY_ROLES)),
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    return {
        "success": True,
        "active": service.list_assigned_active(staff.id),
        "history": service.list_rider_history(staff.id),
    }


@router.patch("/orders/{order_id}/status")
async def update_delivery_status(
    order_id: str,
    payload: DeliveryStatusRequest,
    staff: StaffUser = Depends(require_staff_roles(*DELIVERY_ROLES)),
    service: DeliveryService = Depends(get_delivery_service),
) -> dict:
    updated = service.update_delivery_status(
        order_id, payload.status, actor_id=staff.id, actor_role=staff.role
    )
    return {"success": True, "delivery": updated}
