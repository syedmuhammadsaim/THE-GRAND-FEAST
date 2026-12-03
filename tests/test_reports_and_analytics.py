"""Phase 11 tests: sales/order/product/customer/payment/inventory/coupon reports & CSV export."""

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
        secret_key="phase-11-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_reports_analytics_and_csv_export(tmp_path: Path) -> None:
    """Reports compute live PKR analytics from JSON orders and export formula-safe CSV."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        admin = staff_svc.create_staff(
            full_name="Admin P11",
            email="adm_p11@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        staff_svc.create_staff(
            full_name="Rider P11",
            email="rider_p11@grandfeast.test",
            password="RiderPassword123!",
            role=UserRole.DELIVERY_STAFF,
            actor=admin,
        )

        # Create product, coupon, and place order
        client.post(
            "/api/admin/auth/login",
            json={"email": "adm_p11@grandfeast.test", "password": "AdminPassword123!"},
        )
        cat = client.post("/api/categories", json={"name": "BBQ & Grill"}).json()["item"]
        prod = client.post(
            "/api/products",
            json={
                "name": "Seekh Kebab",
                "category_id": cat["id"],
                "regular_price_pkr": 1000,
                "stock_quantity": 30,
            },
        ).json()["item"]
        client.post(
            "/api/coupons",
            json={
                "code": "REP100",
                "discount_type": "fixed",
                "discount_value": 100,
                "min_order_pkr": 500,
            },
        )

        client.post("/api/cart/items", json={"product_id": prod["id"], "quantity": 2})
        client.post("/api/cart/coupon", json={"code": "REP100"})
        client.post(
            "/api/checkout",
            json={
                "full_name": "=FormulaInject",
                "phone": "03001234567",
                "email": "rep@example.com",
                "delivery_address": "Street 1",
                "city": "Lahore",
                "idempotency_key": "idem-p11-rep-001",
            },
        )

        # Verify all report endpoints
        for period in ("daily", "weekly", "monthly", "yearly"):
            sales = client.get("/api/reports/sales", params={"period": period})
            assert sales.status_code == 200
            assert sales.json()["report"]["order_count"] == 1
            assert sales.json()["report"]["total_revenue_pkr"] == 2050

        assert client.get("/api/reports/orders").json()["report"]["total_orders"] == 1
        assert client.get("/api/reports/products").json()["items"][0]["quantity_sold"] == 2
        assert client.get("/api/reports/customers").json()["items"][0]["total_spent_pkr"] == 2050
        assert client.get("/api/reports/payments").json()["report"]["total_transactions"] == 1
        assert client.get("/api/reports/inventory").json()["report"]["total_products"] == 1
        assert (
            client.get("/api/reports/coupons").json()["items"][0]["total_discount_granted_pkr"]
            == 100
        )

        # CSV export & formula injection neutralization
        csv_res = client.get("/api/reports/export/orders")
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]
        assert "'=FormulaInject" in csv_res.text

        # Admin reports HTML page renders
        assert client.get("/admin/reports").status_code == 200
        client.post("/api/admin/auth/logout")

        # Delivery staff blocked from reports (403)
        client.post(
            "/api/admin/auth/login",
            json={"email": "rider_p11@grandfeast.test", "password": "RiderPassword123!"},
        )
        assert client.get("/api/reports/sales").status_code == 403
