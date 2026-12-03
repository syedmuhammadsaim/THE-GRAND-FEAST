"""Reports, analytics, and CSV export API endpoints (/api/reports)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from app.core.permissions import UserRole
from app.dependencies import get_reporting_service, require_staff_roles
from app.models.staff import StaffUser
from app.services.reporting_service import ReportingService

router = APIRouter(prefix="/api/reports", tags=["Reports"])

REPORT_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)


@router.get("/sales")
async def get_sales_report(
    period: str = Query(default="daily", pattern="^(daily|weekly|monthly|yearly)$"),
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "report": service.sales_report(period=period)}


@router.get("/orders")
async def get_order_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "report": service.order_report()}


@router.get("/products")
async def get_product_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "items": service.product_performance()}


@router.get("/customers")
async def get_customer_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "items": service.customer_report()}


@router.get("/payments")
async def get_payment_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "report": service.payment_report()}


@router.get("/inventory")
async def get_inventory_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "report": service.inventory_report()}


@router.get("/coupons")
async def get_coupon_report(
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> dict:
    return {"success": True, "items": service.coupon_report()}


@router.get("/export/{report_type}")
async def export_report_csv(
    report_type: str,
    _staff: StaffUser = Depends(require_staff_roles(*REPORT_ROLES)),
    service: ReportingService = Depends(get_reporting_service),
) -> Response:
    csv_data = service.export_csv(report_type)
    safe_name = "".join(ch for ch in report_type if ch.isalnum() or ch == "_") or "orders"
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="tgf_{safe_name}_report.csv"'},
    )
