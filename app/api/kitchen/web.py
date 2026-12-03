"""Kitchen Display System HTML dashboard at /kitchen."""

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.kitchen.routes import KITCHEN_ROLES
from app.dependencies import get_kitchen_service, get_optional_staff
from app.models.staff import StaffUser
from app.services.kitchen_service import KitchenService

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/kitchen", include_in_schema=False)


@router.get("", response_class=HTMLResponse, response_model=None)
async def kitchen_dashboard(
    request: Request,
    staff: StaffUser | None = Depends(get_optional_staff),
    kitchen: KitchenService = Depends(get_kitchen_service),
) -> HTMLResponse | RedirectResponse:
    if staff is None or staff.role not in KITCHEN_ROLES:
        return RedirectResponse(url="/admin/login", status_code=303)
    board = kitchen.get_kitchen_board()
    return templates.TemplateResponse(
        request,
        "kitchen/dashboard.html",
        {
            "request": request,
            "staff": staff,
            "page_title": "Kitchen Display | THE GRAND FEAST",
            "board": board,
        },
    )
