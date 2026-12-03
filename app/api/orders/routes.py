"""Order history, tracking, cancellation, and staff status transition endpoints."""

from fastapi import APIRouter, Depends, Query

from app.core.exceptions import ForbiddenError
from app.core.permissions import UserRole
from app.dependencies import (
    get_current_customer,
    get_optional_customer,
    get_optional_staff,
    get_order_service,
    require_staff_roles,
)
from app.models.customer import Customer
from app.models.order import OrderStatus
from app.models.staff import StaffUser
from app.schemas.payment import OrderCancelRequest, OrderStatusUpdateRequest
from app.services.order_service import OrderService

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.get("/my")
async def list_my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    customer: Customer = Depends(get_current_customer),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Return authenticated customer's order history."""
    res = order_service.list_orders(customer_id=customer.id, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [o.model_dump(mode="json") for o in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.get("/track/{order_number}")
async def track_order(
    order_number: str,
    phone: str | None = Query(default=None),
    customer: Customer | None = Depends(get_optional_customer),
    staff: StaffUser | None = Depends(get_optional_staff),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Track an order by order number (requires phone verification, owner, or staff)."""
    order = order_service.get_by_order_number(order_number)
    is_owner = customer is not None and order.customer_id == customer.id
    is_staff = staff is not None
    phone_matches = phone is not None and phone.strip() == order.customer_phone.strip()
    if not (is_owner or is_staff or phone_matches):
        raise ForbiddenError("Phone number verification is required to track this order.")
    return {
        "success": True,
        "order": {
            "order_number": order.order_number,
            "order_status": order.order_status.value,
            "payment_method": order.payment_method.value,
            "payment_status": order.payment_status.value,
            "total_pkr": order.total_pkr,
            "estimated_prep_minutes": order.estimated_prep_minutes,
            "created_at": order.created_at.isoformat(),
            "status_history": [h.model_dump(mode="json") for h in order.status_history],
        },
    }


@router.get("/{order_id}")
async def get_order_detail(
    order_id: str,
    customer: Customer | None = Depends(get_optional_customer),
    staff: StaffUser | None = Depends(get_optional_staff),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Return full order details to the owning customer or staff."""
    order = order_service.get_order(order_id)
    if staff is None and (customer is None or order.customer_id != customer.id):
        raise ForbiddenError("You do not have permission to view this order.")
    return {"success": True, "order": order.model_dump(mode="json")}


@router.post("/{order_id}/cancel")
async def cancel_my_order(
    order_id: str,
    payload: OrderCancelRequest,
    customer: Customer = Depends(get_current_customer),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Allow customer to cancel their own Pending or Confirmed order."""
    updated = order_service.cancel_by_customer(order_id, customer.id, payload.reason)
    return {"success": True, "order": updated.model_dump(mode="json")}


@router.patch("/{order_id}/status")
async def update_order_status(
    order_id: str,
    payload: OrderStatusUpdateRequest,
    staff: StaffUser = Depends(
        require_staff_roles(
            UserRole.SUPER_ADMIN,
            UserRole.ADMIN,
            UserRole.MANAGER,
            UserRole.KITCHEN_STAFF,
            UserRole.DELIVERY_STAFF,
        )
    ),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Transition an order status using controlled state machine rules."""
    updated = order_service.transition_status(
        order_id, payload.status, actor=staff.id, note=payload.note
    )
    return {"success": True, "order": updated.model_dump(mode="json")}


@router.get("")
async def list_all_orders(
    q: str | None = Query(default=None),
    status_filter: OrderStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _staff: StaffUser = Depends(
        require_staff_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)
    ),
    order_service: OrderService = Depends(get_order_service),
) -> dict:
    """Admin/Manager paginated order list."""
    res = order_service.list_orders(
        search=q, status_filter=status_filter, page=page, page_size=page_size
    )
    return {
        "success": True,
        "items": [o.model_dump(mode="json") for o in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }
