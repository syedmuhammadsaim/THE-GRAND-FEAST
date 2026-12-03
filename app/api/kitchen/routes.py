"""Kitchen API endpoints and WebSocket live feed (/api/kitchen, /ws/kitchen)."""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.core.permissions import UserRole
from app.dependencies import get_kitchen_service, require_staff_roles
from app.models.order import OrderStatus
from app.models.staff import StaffUser
from app.services.kitchen_service import KitchenService, kitchen_ws_manager

router = APIRouter(tags=["Kitchen"])

KITCHEN_ROLES = (
    UserRole.KITCHEN_STAFF,
    UserRole.MANAGER,
    UserRole.ADMIN,
    UserRole.SUPER_ADMIN,
)


class KitchenStatusRequest(BaseModel):
    status: OrderStatus


class KitchenPriorityRequest(BaseModel):
    is_priority: bool


@router.get("/api/kitchen/orders")
async def get_kitchen_orders(
    _staff: StaffUser = Depends(require_staff_roles(*KITCHEN_ROLES)),
    kitchen: KitchenService = Depends(get_kitchen_service),
) -> dict:
    return {"success": True, "board": kitchen.get_kitchen_board()}


@router.patch("/api/kitchen/orders/{order_id}/status")
async def update_kitchen_order_status(
    order_id: str,
    payload: KitchenStatusRequest,
    staff: StaffUser = Depends(require_staff_roles(*KITCHEN_ROLES)),
    kitchen: KitchenService = Depends(get_kitchen_service),
) -> dict:
    updated = kitchen.update_kitchen_status(order_id, payload.status, actor=staff.id)
    await kitchen_ws_manager.broadcast(
        {"event": "kitchen_update", "order_id": updated.id, "status": updated.order_status.value}
    )
    return {"success": True, "order": updated.model_dump(mode="json")}


@router.patch("/api/kitchen/orders/{order_id}/priority")
async def toggle_kitchen_priority(
    order_id: str,
    payload: KitchenPriorityRequest,
    _staff: StaffUser = Depends(require_staff_roles(*KITCHEN_ROLES)),
    kitchen: KitchenService = Depends(get_kitchen_service),
) -> dict:
    updated = kitchen.set_priority(order_id, payload.is_priority)
    await kitchen_ws_manager.broadcast(
        {"event": "priority_update", "order_id": updated.id, "is_priority": updated.is_priority}
    )
    return {"success": True, "order": updated.model_dump(mode="json")}


@router.websocket("/ws/kitchen")
async def kitchen_websocket(websocket: WebSocket) -> None:
    """Real-time WebSocket stream for Kitchen Display updates."""
    await kitchen_ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        kitchen_ws_manager.disconnect(websocket)
