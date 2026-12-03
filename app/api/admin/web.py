"""Admin Panel HTML routes at /admin."""

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.api.admin.routes import ADMIN_PANEL_ROLES, set_staff_cookie
from app.config import Settings
from app.core.exceptions import AppError
from app.core.security import generate_csrf_token, verify_csrf_token
from app.dependencies import (
    STAFF_SESSION_COOKIE,
    get_app_settings,
    get_audit_service,
    get_catalog_service,
    get_content_service,
    get_customer_auth_service,
    get_optional_staff,
    get_order_service,
    get_payment_service,
    get_staff_auth_service,
    get_storage_manager,
)
from app.models.staff import StaffUser
from app.services.admin_dashboard_service import AdminDashboardService
from app.services.audit_service import AuditService
from app.services.catalog_service import CatalogService
from app.services.content_service import ContentService
from app.services.customer_auth_service import CustomerAuthService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.services.reporting_service import ReportingService
from app.services.staff_auth_service import StaffAuthService
from app.storage.registry import StorageManager

TEMPLATES_DIR = Path(__file__).resolve().parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/admin", include_in_schema=False)


def _admin_ctx(
    request: Request,
    settings: Settings,
    staff: StaffUser | None,
    active_tab: str,
    page_title: str,
    **extra: object,
) -> dict:
    return {
        "request": request,
        "staff": staff,
        "active_tab": active_tab,
        "page_title": f"{page_title} | Admin — THE GRAND FEAST",
        "csrf_token": generate_csrf_token(settings.secret_key),
        **extra,
    }


def _require_admin_page(staff: StaffUser | None) -> RedirectResponse | None:
    if staff is None or staff.role not in ADMIN_PANEL_ROLES:
        return RedirectResponse(url="/admin/login", status_code=303)
    return None


@router.get("/login", response_class=HTMLResponse, response_model=None)
async def admin_login_page(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
) -> HTMLResponse | RedirectResponse:
    if staff is not None and staff.role in ADMIN_PANEL_ROLES:
        return RedirectResponse(url="/admin", status_code=303)
    return templates.TemplateResponse(
        request,
        "admin/login.html",
        _admin_ctx(request, settings, None, "login", "Staff Sign In"),
    )


@router.post("/login", response_model=None)
async def admin_login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> HTMLResponse | RedirectResponse:
    try:
        if not verify_csrf_token(csrf_token, settings.secret_key):
            raise AppError("Form session expired. Please try again.", status_code=403)
        client_ip = request.client.host if request.client else "unknown"
        staff, raw_token = staff_service.login(email, password, client_ip=client_ip)
        redirect = RedirectResponse(url="/admin", status_code=303)
        set_staff_cookie(redirect, raw_token, settings)
        return redirect
    except AppError as exc:
        return templates.TemplateResponse(
            request,
            "admin/login.html",
            _admin_ctx(
                request, settings, None, "login", "Staff Sign In", error_message=exc.message
            ),
            status_code=400,
        )


@router.post("/logout")
async def admin_logout_submit(
    request: Request,
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> RedirectResponse:
    if verify_csrf_token(csrf_token, settings.secret_key):
        raw_token = request.cookies.get(STAFF_SESSION_COOKIE)
        staff_service.logout(raw_token, actor=staff)
    redirect = RedirectResponse(url="/admin/login", status_code=303)
    redirect.delete_cookie(key=STAFF_SESSION_COOKIE, path="/")
    return redirect


@router.get("", response_class=HTMLResponse, response_model=None)
async def admin_dashboard(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    summary = AdminDashboardService(settings).get_summary()
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        _admin_ctx(request, settings, staff, "dashboard", "Dashboard", summary=summary),
    )


@router.get("/products", response_class=HTMLResponse, response_model=None)
async def admin_products(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
    catalog: CatalogService = Depends(get_catalog_service),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    categories = catalog.list_categories(active_only=False)
    products = catalog.list_products(page=1, page_size=100).items
    return templates.TemplateResponse(
        request,
        "admin/products.html",
        _admin_ctx(
            request,
            settings,
            staff,
            "products",
            "Products & Categories",
            categories=categories,
            products=products,
        ),
    )


@router.get("/orders", response_class=HTMLResponse, response_model=None)
async def admin_orders(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
    order_service: OrderService = Depends(get_order_service),
    payment_service: PaymentService = Depends(get_payment_service),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    orders = order_service.list_orders(page=1, page_size=50).items
    payments_by_order = {
        tx.order_id: tx for tx in payment_service.payment_repo.list_all()
    }
    return templates.TemplateResponse(
        request,
        "admin/orders.html",
        _admin_ctx(
            request,
            settings,
            staff,
            "orders",
            "Orders & Payments",
            orders=orders,
            payments_by_order=payments_by_order,
        ),
    )


@router.get("/customers", response_class=HTMLResponse, response_model=None)
async def admin_customers(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
    cust_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    customers = cust_service.customer_repo.query(page=1, page_size=100).items
    return templates.TemplateResponse(
        request,
        "admin/customers.html",
        _admin_ctx(
            request, settings, staff, "customers", "Customers", customers=customers
        ),
    )


@router.get("/system", response_class=HTMLResponse, response_model=None)
async def admin_system(
    request: Request,
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
    content_service: ContentService = Depends(get_content_service),
    audit_service: AuditService = Depends(get_audit_service),
    manager: StorageManager = Depends(get_storage_manager),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    return templates.TemplateResponse(
        request,
        "admin/system.html",
        _admin_ctx(
            request,
            settings,
            staff,
            "system",
            "System, Staff & Audit",
            staff_list=staff_service.list_staff(),
            ws=content_service.get_website_settings(),
            audit_logs=audit_service.list_logs(page=1, page_size=30).items,
            backups=manager.backup_service.list_backups(),
        ),
    )


@router.get("/reports", response_class=HTMLResponse, response_model=None)
async def admin_reports(
    request: Request,
    period: str = "monthly",
    settings: Settings = Depends(get_app_settings),
    staff: StaffUser | None = Depends(get_optional_staff),
) -> HTMLResponse | RedirectResponse:
    redir = _require_admin_page(staff)
    if redir:
        return redir
    rep = ReportingService(settings)
    return templates.TemplateResponse(
        request,
        "admin/reports.html",
        _admin_ctx(
            request,
            settings,
            staff,
            "reports",
            "Reports & Analytics",
            sales=rep.sales_report(period=period),
            order_rep=rep.order_report(),
            product_perf=rep.product_performance()[:10],
            payment_rep=rep.payment_report(),
            coupon_rep=rep.coupon_report(),
        ),
    )
