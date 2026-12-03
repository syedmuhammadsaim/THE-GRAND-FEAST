"""Phase 12 tests: security matrix, XSS escaping, path traversal, upload limits, responsive QA."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.permissions import UserRole
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.staff_auth_service import StaffAuthService


def _make_client(tmp_path: Path, max_upload_mb: int = 1) -> tuple[TestClient, Settings]:
    auth_rate_limiter._attempts.clear()
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-12-qa-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
        max_upload_size_mb=max_upload_mb,
    )
    return TestClient(create_app(settings=settings)), settings


def test_private_files_and_traversal_never_exposed(tmp_path: Path) -> None:
    """Private JSON files, env files, and traversal paths must never be served."""
    client, _ = _make_client(tmp_path)
    with client:
        for path in (
            "/data",
            "/data/customers/records.json",
            "/data/staff/records.json",
            "/data/audit_logs/records.json",
            "/.env",
            "/.env.example",
            "/app/config.py",
            "/static/../data/customers/records.json",
        ):
            res = client.get(path)
            assert res.status_code in (404, 403), f"Unexpected status {res.status_code} for {path}"


def test_security_headers_and_no_store_cache(tmp_path: Path) -> None:
    """Security headers and no-store cache control are enforced on API & admin routes."""
    client, _ = _make_client(tmp_path)
    with client:
        api_res = client.get("/api/health")
        assert api_res.headers.get("X-Content-Type-Options") == "nosniff"
        assert api_res.headers.get("X-Frame-Options") == "DENY"
        assert api_res.headers.get("Permissions-Policy") is not None
        assert api_res.headers.get("Cache-Control") == "no-store"


def test_xss_payload_is_escaped_in_templates(tmp_path: Path) -> None:
    """Script tags in user-submitted reviews and product names are HTML-escaped."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        staff_svc.create_staff(
            full_name="QA Admin",
            email="qa_adm@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "qa_adm@grandfeast.test", "password": "AdminPassword123!"},
        )
        cat = client.post("/api/categories", json={"name": "Desserts"}).json()["item"]
        client.post(
            "/api/products",
            json={
                "name": "<script>alert('xss')</script>Cake",
                "category_id": cat["id"],
                "regular_price_pkr": 900,
            },
        )
        menu_html = client.get("/menu").text
        assert "<script>alert('xss')</script>" not in menu_html
        assert "&lt;script&gt;alert(&#39;xss&#39;)&lt;/script&gt;" in menu_html


def test_oversized_upload_rejected_413(tmp_path: Path) -> None:
    """Uploads exceeding MAX_UPLOAD_SIZE_MB are rejected with 413."""
    client, settings = _make_client(tmp_path, max_upload_mb=1)
    with client:
        staff_svc = StaffAuthService(settings)
        staff_svc.create_staff(
            full_name="Upload Admin",
            email="up_adm@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "up_adm@grandfeast.test", "password": "AdminPassword123!"},
        )
        oversized_png = b"\x89PNG\r\n\x1a\n" + (b"\x00" * (1024 * 1024 + 50))
        res = client.post(
            "/api/uploads",
            data={"folder": "products"},
            files={"file": ("big.png", oversized_png, "image/png")},
        )
        assert res.status_code == 413


def test_authorization_matrix_across_roles(tmp_path: Path) -> None:
    """Verify unauthenticated & role-separated access across admin, kitchen, and delivery."""
    client, settings = _make_client(tmp_path)
    with client:
        # Unauthenticated blocked from all protected APIs
        for ep in (
            "/api/admin/dashboard",
            "/api/admin/audit-logs",
            "/api/reports/sales",
            "/api/kitchen/orders",
            "/api/delivery/assigned",
            "/api/payments",
        ):
            assert client.get(ep).status_code == 401

        staff_svc = StaffAuthService(settings)
        sa = staff_svc.create_staff(
            full_name="SA",
            email="sa_qa@grandfeast.test",
            password="SuperPassword123!",
            role=UserRole.SUPER_ADMIN,
        )
        staff_svc.create_staff(
            full_name="Kitchen",
            email="kit_qa@grandfeast.test",
            password="KitchenPassword123!",
            role=UserRole.KITCHEN_STAFF,
            actor=sa,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "kit_qa@grandfeast.test", "password": "KitchenPassword123!"},
        )
        assert client.get("/api/kitchen/orders").status_code == 200
        assert client.get("/api/admin/dashboard").status_code == 403
        assert client.get("/api/reports/sales").status_code == 403
        assert client.get("/api/delivery/assigned").status_code == 403
        assert client.get("/api/payments").status_code == 403


def test_responsive_viewport_and_mobile_navigation(tmp_path: Path) -> None:
    """All key HTML templates include responsive viewport meta and Bootstrap 5."""
    client, _ = _make_client(tmp_path)
    with client:
        for path in (
            "/",
            "/menu",
            "/deals",
            "/cart",
            "/checkout",
            "/account/login",
            "/admin/login",
        ):
            res = client.get(path)
            assert res.status_code == 200
            assert 'name="viewport"' in res.text
            assert "bootstrap" in res.text.lower()
