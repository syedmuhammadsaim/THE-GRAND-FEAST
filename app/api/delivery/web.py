"""Delivery Staff Dashboard HTML view at /delivery."""

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.delivery.routes import DELIVERY_ROLES
from app.dependencies import get_delivery_service, get_optional_staff
from app.models.staff import StaffUser
from app.services.delivery_service import DeliveryService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/delivery", include_in_schema=False)


@router.get("", response_class=HTMLResponse, response_model=None)
async def delivery_dashboard(
    request: Request,
    staff: StaffUser | None = Depends(get_optional_staff),
    service: DeliveryService = Depends(get_delivery_service),
) -> HTMLResponse | RedirectResponse:
    if staff is None or staff.role not in DELIVERY_ROLES:
        return RedirectResponse(url="/admin/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "delivery/dashboard.html",
        {
            "request": request,
            "staff": staff,
            "page_title": "Delivery Dashboard | THE GRAND FEAST",
            "active_deliveries": service.list_assigned_active(staff.id),
            "delivery_history": service.list_rider_history(staff.id),
        },
    )
