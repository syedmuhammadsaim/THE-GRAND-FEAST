"""Notification history and dispatch endpoints (/api/notifications)."""

from fastapi import APIRouter, Depends, Query

from app.core.permissions import UserRole
from app.dependencies import (
    get_current_customer,
    get_notification_service,
    require_staff_roles,
)
from app.models.customer import Customer
from app.models.staff import StaffUser
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("/my")
async def list_my_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    customer: Customer = Depends(get_current_customer),
    service: NotificationService = Depends(get_notification_service),
) -> dict:
    res = service.list_notifications(recipient=customer.id, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [n.model_dump(mode="json") for n in res.items],
        "total": res.total,
    }


@router.get("")
async def list_all_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _staff: StaffUser = Depends(
        require_staff_roles(UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)
    ),
    service: NotificationService = Depends(get_notification_service),
) -> dict:
    res = service.list_notifications(page=page, page_size=page_size)
    return {
        "success": True,
        "items": [n.model_dump(mode="json") for n in res.items],
        "total": res.total,
    }


@router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    customer: Customer = Depends(get_current_customer),
    service: NotificationService = Depends(get_notification_service),
) -> dict:
    rec = service.repo.get_or_raise(notification_id)
    if rec.recipient != customer.id:
        from app.core.exceptions import ForbiddenError

        raise ForbiddenError("Cannot modify another user's notification.")
    updated = service.mark_read(notification_id)
    return {"success": True, "item": updated.model_dump(mode="json")}
