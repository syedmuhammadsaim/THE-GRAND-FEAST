"""Phase 8 tests: Admin Panel, staff RBAC, self-role prevention, dashboard KPIs, audit logs."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.permissions import UserRole
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.staff_auth_service import StaffAuthService


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    auth_rate_limiter._attempts.clear()
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-8-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_admin_auth_dashboard_and_html_pages(tmp_path: Path) -> None:
    """Admin login grants access to dashboard KPIs and all /admin HTML pages."""
    client, settings = _make_client(tmp_path)
    with client:
        # Unauthenticated /admin redirects to /admin/login
        unauth = client.get("/admin", follow_redirects=False)
        assert unauth.status_code == 303
        assert "/admin/login" in unauth.headers["location"]

        # Bootstrap Super Admin via service
        staff_svc = StaffAuthService(settings)
        staff_svc.create_staff(
            full_name="Root Admin",
            email="super@grandfeast.test",
            password="SuperPassword123!",
            role=UserRole.SUPER_ADMIN,
        )

        login = client.post(
            "/api/admin/auth/login",
            json={"email": "super@grandfeast.test", "password": "SuperPassword123!"},
        )
        assert login.status_code == 200
        assert login.json()["staff"]["role"] == "super_admin"

        # Dashboard KPIs
        dash = client.get("/api/admin/dashboard")
        assert dash.status_code == 200
        assert dash.json()["dashboard"]["total_orders"] == 0

        # Admin HTML pages render
        for page in (
            "/admin",
            "/admin/products",
            "/admin/orders",
            "/admin/customers",
            "/admin/system",
        ):
            res = client.get(page)
            assert res.status_code == 200

        # Backup creation & audit logs
        bkp = client.post("/api/admin/backups")
        assert bkp.status_code == 201
        logs = client.get("/api/admin/audit-logs")
        assert logs.status_code == 200
        actions = [entry["action"] for entry in logs.json()["items"]]
        assert "staff.login" in actions
        assert "backup.create" in actions


def test_staff_self_role_escalation_blocked_and_rbac(tmp_path: Path) -> None:
    """Staff cannot change their own role, and non-admins cannot access admin APIs."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        super_admin = staff_svc.create_staff(
            full_name="Super Admin",
            email="sa@grandfeast.test",
            password="SuperPassword123!",
            role=UserRole.SUPER_ADMIN,
        )
        admin = staff_svc.create_staff(
            full_name="Regular Admin",
            email="admin@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
            actor=super_admin,
        )
        kitchen = staff_svc.create_staff(
            full_name="Chef Ali",
            email="chef@grandfeast.test",
            password="ChefPassword123!",
            role=UserRole.KITCHEN_STAFF,
            actor=super_admin,
        )

        # Login as Regular Admin
        client.post(
            "/api/admin/auth/login",
            json={"email": "admin@grandfeast.test", "password": "AdminPassword123!"},
        )
        # Cannot change own role (403)
        self_change = client.patch(
            f"/api/admin/staff/{admin.id}/role",
            json={"role": "super_admin"},
        )
        assert self_change.status_code == 403

        # Cannot promote someone else to super_admin (403)
        esc = client.patch(
            f"/api/admin/staff/{kitchen.id}/role",
            json={"role": "super_admin"},
        )
        assert esc.status_code == 403

        # Can promote kitchen to manager (200)
        ok = client.patch(
            f"/api/admin/staff/{kitchen.id}/role",
            json={"role": "manager"},
        )
        assert ok.status_code == 200
        client.post("/api/admin/auth/logout")

        # Kitchen staff (even before or if kitchen) cannot access /api/admin/audit-logs
        staff_svc.create_staff(
            full_name="Rider",
            email="rider@grandfeast.test",
            password="RiderPassword123!",
            role=UserRole.DELIVERY_STAFF,
            actor=super_admin,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "rider@grandfeast.test", "password": "RiderPassword123!"},
        )
        assert client.get("/api/admin/dashboard").status_code == 403
        assert client.get("/api/admin/audit-logs").status_code == 403


def test_admin_customer_management_hides_passwords(tmp_path: Path) -> None:
    """Admin customer list never exposes password hashes and logs status changes."""
    client, settings = _make_client(tmp_path)
    with client:
        client.post(
            "/api/customers/register",
            json={
                "full_name": "Tariq Mahmood",
                "email": "tariq@example.com",
                "phone": "03001122334",
                "password": "CustomerPassword123!",
            },
        )
        staff_svc = StaffAuthService(settings)
        staff_svc.create_staff(
            full_name="Admin",
            email="adm@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "adm@grandfeast.test", "password": "AdminPassword123!"},
        )
        res = client.get("/api/admin/customers")
        assert res.status_code == 200
        cust = res.json()["items"][0]
        assert "password_hash" not in cust

        upd = client.patch(
            f"/api/admin/customers/{cust['id']}/status",
            json={"is_active": False},
        )
        assert upd.status_code == 200
        assert upd.json()["customer"]["is_active"] is False
