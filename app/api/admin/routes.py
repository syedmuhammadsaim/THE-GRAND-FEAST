"""Admin API endpoints: staff auth, dashboard, customers, staff RBAC, audit logs, backups."""

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field

from app.config import Settings
from app.core.permissions import UserRole
from app.dependencies import (
    STAFF_SESSION_COOKIE,
    get_app_settings,
    get_audit_service,
    get_customer_auth_service,
    get_optional_staff,
    get_staff_auth_service,
    get_storage_manager,
    require_staff_roles,
)
from app.models.staff import StaffUser
from app.schemas.customer import CustomerPublic
from app.services.admin_dashboard_service import AdminDashboardService
from app.services.audit_service import AuditService
from app.services.customer_auth_service import CustomerAuthService
from app.services.staff_auth_service import StaffAuthService
from app.storage.registry import StorageManager

router = APIRouter(prefix="/api/admin", tags=["Admin"])

ADMIN_PANEL_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN, UserRole.MANAGER)
HIGH_ADMIN_ROLES = (UserRole.SUPER_ADMIN, UserRole.ADMIN)


class StaffLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole


class StaffRoleUpdateRequest(BaseModel):
    role: UserRole


class CustomerStatusUpdateRequest(BaseModel):
    is_active: bool


def set_staff_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=STAFF_SESSION_COOKIE,
        value=token,
        max_age=12 * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )


# --- Staff Auth ---
@router.post("/auth/login")
async def staff_login(
    payload: StaffLoginRequest,
    request: Request,
    response: Response,
    settings: Settings = Depends(get_app_settings),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    staff, raw_token = staff_service.login(
        payload.email, payload.password, client_ip=client_ip
    )
    set_staff_cookie(response, raw_token, settings)
    return {
        "success": True,
        "staff": {
            "id": staff.id,
            "full_name": staff.full_name,
            "email": staff.email,
            "role": staff.role.value,
        },
    }


@router.post("/auth/logout")
async def staff_logout(
    request: Request,
    response: Response,
    staff: StaffUser | None = Depends(get_optional_staff),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> dict:
    raw_token = request.cookies.get(STAFF_SESSION_COOKIE)
    staff_service.logout(raw_token, actor=staff)
    response.delete_cookie(key=STAFF_SESSION_COOKIE, path="/")
    return {"success": True}


@router.get("/auth/me")
async def staff_me(
    staff: StaffUser = Depends(require_staff_roles()),
) -> dict:
    return {
        "success": True,
        "staff": {
            "id": staff.id,
            "full_name": staff.full_name,
            "email": staff.email,
            "role": staff.role.value,
        },
    }


# --- Dashboard ---
@router.get("/dashboard")
async def get_dashboard(
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_PANEL_ROLES)),
    settings: Settings = Depends(get_app_settings),
) -> dict:
    summary = AdminDashboardService(settings).get_summary()
    return {"success": True, "dashboard": summary}


# --- Customer Management ---
@router.get("/customers")
async def list_customers(
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _staff: StaffUser = Depends(require_staff_roles(*ADMIN_PANEL_ROLES)),
    cust_service: CustomerAuthService = Depends(get_customer_auth_service),
) -> dict:
    res = cust_service.customer_repo.query(
        search=q,
        search_fields=("full_name", "email", "phone"),
        sort_key=lambda c: c.created_at,
        descending=True,
        page=page,
        page_size=page_size,
    )
    return {
        "success": True,
        "items": [CustomerPublic.model_validate(c).model_dump(mode="json") for c in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


@router.patch("/customers/{customer_id}/status")
async def set_customer_status(
    customer_id: str,
    payload: CustomerStatusUpdateRequest,
    staff: StaffUser = Depends(require_staff_roles(*ADMIN_PANEL_ROLES)),
    cust_service: CustomerAuthService = Depends(get_customer_auth_service),
    audit: AuditService = Depends(get_audit_service),
) -> dict:
    updated = cust_service.customer_repo.update(customer_id, {"is_active": payload.is_active})
    audit.log(
        actor_id=staff.id,
        actor_email=staff.email,
        actor_role=staff.role.value,
        action="customer.status_change",
        target_type="customer",
        target_id=customer_id,
        details=f"is_active={payload.is_active}",
    )
    return {
        "success": True,
        "customer": CustomerPublic.model_validate(updated).model_dump(mode="json"),
    }


# --- Staff & Roles ---
@router.get("/staff")
async def list_staff(
    _staff: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> dict:
    return {"success": True, "items": staff_service.list_staff()}


@router.post("/staff", status_code=status.HTTP_201_CREATED)
async def create_staff(
    payload: StaffCreateRequest,
    actor: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> dict:
    created = staff_service.create_staff(
        full_name=payload.full_name,
        email=payload.email,
        password=payload.password,
        role=payload.role,
        actor=actor,
    )
    return {
        "success": True,
        "staff": {
            "id": created.id,
            "full_name": created.full_name,
            "email": created.email,
            "role": created.role.value,
            "is_active": created.is_active,
        },
    }


@router.patch("/staff/{staff_id}/role")
async def update_staff_role(
    staff_id: str,
    payload: StaffRoleUpdateRequest,
    actor: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    staff_service: StaffAuthService = Depends(get_staff_auth_service),
) -> dict:
    updated = staff_service.update_staff_role(staff_id, payload.role, actor=actor)
    return {
        "success": True,
        "staff": {"id": updated.id, "email": updated.email, "role": updated.role.value},
    }


# --- Audit Logs (Immutable, Admin-only) ---
@router.get("/audit-logs")
async def list_audit_logs(
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _staff: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    audit: AuditService = Depends(get_audit_service),
) -> dict:
    res = audit.list_logs(search=q, page=page, page_size=page_size)
    return {
        "success": True,
        "items": [a.model_dump(mode="json") for a in res.items],
        "total": res.total,
        "page": res.page,
        "total_pages": res.total_pages,
    }


# --- Backups ---
@router.get("/backups")
async def list_backups(
    _staff: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    manager: StorageManager = Depends(get_storage_manager),
) -> dict:
    return {"success": True, "items": manager.backup_service.list_backups()}


@router.post("/backups", status_code=status.HTTP_201_CREATED)
async def create_backup(
    staff: StaffUser = Depends(require_staff_roles(*HIGH_ADMIN_ROLES)),
    manager: StorageManager = Depends(get_storage_manager),
    audit: AuditService = Depends(get_audit_service),
) -> dict:
    info = manager.backup_service.create_backup(label="admin")
    audit.log(
        actor_id=staff.id,
        actor_email=staff.email,
        actor_role=staff.role.value,
        action="backup.create",
        target_type="backup",
        target_id=info["filename"],
    )
    return {"success": True, "backup": info}


@router.post("/backups/{filename}/restore")
async def restore_backup(
    filename: str,
    staff: StaffUser = Depends(require_staff_roles(UserRole.SUPER_ADMIN)),
    manager: StorageManager = Depends(get_storage_manager),
    audit: AuditService = Depends(get_audit_service),
) -> dict:
    info = manager.backup_service.restore_backup(filename)
    audit.log(
        actor_id=staff.id,
        actor_email=staff.email,
        actor_role=staff.role.value,
        action="backup.restore",
        target_type="backup",
        target_id=filename,
    )
    return {"success": True, "restore": info}
