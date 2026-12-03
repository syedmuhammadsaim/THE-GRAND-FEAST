"""Phase 6 tests: server-side cart, price recalculation, coupons, checkout, and idempotency."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.permissions import UserRole
from app.core.security import generate_secure_token, hash_password, hash_token
from app.dependencies import STAFF_SESSION_COOKIE
from app.main import create_app
from app.models.staff import StaffSession, StaffUser
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-6-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def _seed_admin_catalog(client: TestClient, settings: Settings) -> tuple[str, str]:
    staff_dir = settings.data_path / "staff"
    staff_repo = JsonRepository(
        JsonStore(staff_dir, "staff", filename="records.json"),
        StaffUser,
        id_prefix="stf",
    )
    sess_repo = JsonRepository(
        JsonStore(staff_dir, "staff_sessions", filename="sessions.json"),
        StaffSession,
        id_prefix="stfs",
    )
    staff = staff_repo.create(
        StaffUser(
            id=generate_record_id("stf"),
            full_name="Admin User",
            email="admin_p6@grandfeast.test",
            password_hash=hash_password("AdminSecret123!"),
            role=UserRole.ADMIN,
        )
    )
    raw_token = generate_secure_token(24)
    sess_repo.create(
        StaffSession(
            id=generate_record_id("stfs"),
            staff_id=staff.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(hours=2),
        )
    )
    client.cookies.set(STAFF_SESSION_COOKIE, raw_token)

    cat = client.post("/api/categories", json={"name": "Biryani & Rice"}).json()["item"]
    prod = client.post(
        "/api/products",
        json={
            "name": "Mutton Dum Biryani",
            "category_id": cat["id"],
            "regular_price_pkr": 1500,
            "discounted_price_pkr": 1200,
            "stock_quantity": 5,
        },
    ).json()["item"]
    client.post(
        "/api/coupons",
        json={
            "code": "SAVE200",
            "discount_type": "fixed",
            "discount_value": 200,
            "min_order_pkr": 2000,
            "usage_limit": 10,
        },
    )
    client.cookies.delete(STAFF_SESSION_COOKIE)
    return cat["id"], prod["id"]


def test_cart_operations_and_server_price_calculation(tmp_path: Path) -> None:
    """Cart recalculates prices, delivery, and coupons strictly on the server."""
    client, settings = _make_client(tmp_path)
    with client:
        _, prod_id = _seed_admin_catalog(client, settings)

        # Add 1 item (1200 PKR + 150 default delivery = 1350 PKR)
        r1 = client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1})
        assert r1.status_code == 200
        cart = r1.json()["cart"]
        assert cart["subtotal_pkr"] == 1200
        assert cart["delivery_charge_pkr"] == 150
        assert cart["total_pkr"] == 1350

        # Exceeding stock (5) fails
        over = client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 10})
        assert over.status_code == 422

        # Coupon below min_order (2000) fails
        bad_cpn = client.post("/api/cart/coupon", json={"code": "SAVE200"})
        assert bad_cpn.status_code == 422

        # Update quantity to 3 (3600 PKR >= 3000 free delivery threshold -> delivery=0)
        r2 = client.patch("/api/cart/items", json={"product_id": prod_id, "quantity": 3})
        assert r2.status_code == 200
        assert r2.json()["cart"]["subtotal_pkr"] == 3600
        assert r2.json()["cart"]["delivery_charge_pkr"] == 0

        # Apply coupon SAVE200 -> discount=200, total=3400
        cpn_ok = client.post("/api/cart/coupon", json={"code": "SAVE200"})
        assert cpn_ok.status_code == 200
        assert cpn_ok.json()["cart"]["discount_pkr"] == 200
        assert cpn_ok.json()["cart"]["total_pkr"] == 3400


def test_checkout_idempotency_and_stock_decrement(tmp_path: Path) -> None:
    """Checkout creates one order, decrements stock once, and blocks duplicate submissions."""
    client, settings = _make_client(tmp_path)
    with client:
        _, prod_id = _seed_admin_catalog(client, settings)

        # Empty cart checkout rejected
        empty_res = client.post(
            "/api/checkout",
            json={
                "full_name": "Hamza Raza",
                "phone": "03001112233",
                "email": "hamza@example.com",
                "delivery_address": "Street 12, Gulberg",
                "city": "Lahore",
                "idempotency_key": "idem-empty-001",
            },
        )
        assert empty_res.status_code == 422

        # Add 2 items (2400 PKR) + apply SAVE200 -> 2200 + 150 delivery = 2350
        client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 2})
        client.post("/api/cart/coupon", json={"code": "SAVE200"})

        payload = {
            "full_name": "Hamza Raza",
            "phone": "03001112233",
            "email": "hamza@example.com",
            "delivery_address": "Street 12, Gulberg",
            "city": "Lahore",
            "payment_method": "cash_on_delivery",
            "idempotency_key": "idem-order-123456",
        }
        first = client.post("/api/checkout", json=payload)
        assert first.status_code == 201
        first_data = first.json()
        assert first_data["duplicate"] is False
        assert first_data["order"]["order_number"].startswith("TGF-")
        assert first_data["order"]["total_pkr"] == 2350

        # Stock decremented from 5 to 3
        prod_after = client.get(f"/api/products/{prod_id}").json()["item"]
        assert prod_after["stock_quantity"] == 3

        # Cart cleared after checkout
        assert client.get("/api/cart").json()["cart"]["items"] == []

        # Duplicate submission with same idempotency_key returns same order without double-decrement
        second = client.post("/api/checkout", json=payload)
        assert second.status_code == 201
        assert second.json()["duplicate"] is True
        assert second.json()["order"]["id"] == first_data["order"]["id"]
        assert client.get(f"/api/products/{prod_id}").json()["item"]["stock_quantity"] == 3


def test_cart_and_checkout_web_pages_render(tmp_path: Path) -> None:
    """/cart and /checkout HTML pages render cleanly."""
    client, _ = _make_client(tmp_path)
    with client:
        assert client.get("/cart").status_code == 200
        assert client.get("/checkout").status_code == 200
