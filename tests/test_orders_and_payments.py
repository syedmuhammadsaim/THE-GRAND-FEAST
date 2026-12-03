"""Phase 7 tests: order lifecycle, tracking, invoices, cancellations, and payment verification."""

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.permissions import UserRole
from app.core.security import auth_rate_limiter, generate_secure_token, hash_password, hash_token
from app.dependencies import STAFF_SESSION_COOKIE
from app.main import create_app
from app.models.staff import StaffSession, StaffUser
from app.storage.json_store import JsonStore, generate_record_id
from app.storage.repositories.base import JsonRepository


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    auth_rate_limiter._attempts.clear()
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-7-test-secret-key-value",
        payment_webhook_secret="whsec_test_1234567890",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def _setup_admin_and_product(client: TestClient, settings: Settings) -> tuple[str, str]:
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
            full_name="Admin P7",
            email="admin_p7@grandfeast.test",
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
    cat = client.post("/api/categories", json={"name": "Pizza"}).json()["item"]
    prod = client.post(
        "/api/products",
        json={
            "name": "Crown Crust Pizza",
            "category_id": cat["id"],
            "regular_price_pkr": 2150,
            "stock_quantity": 10,
        },
    ).json()["item"]
    client.cookies.delete(STAFF_SESSION_COOKIE)
    return raw_token, prod["id"]


def test_order_status_transitions_tracking_and_invoice(tmp_path: Path) -> None:
    """Order transitions follow state machine; tracking and invoice enforce ownership/phone."""
    client, settings = _make_client(tmp_path)
    with client:
        admin_token, prod_id = _setup_admin_and_product(client, settings)

        # Register & login customer
        client.post(
            "/api/customers/register",
            json={
                "full_name": "Usman Tariq",
                "email": "usman@example.com",
                "phone": "03005556677",
                "password": "Password123!",
            },
        )
        client.post(
            "/api/customers/login",
            json={"email": "usman@example.com", "password": "Password123!"},
        )

        client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1})
        order = client.post(
            "/api/checkout",
            json={
                "full_name": "Usman Tariq",
                "phone": "03005556677",
                "email": "usman@example.com",
                "delivery_address": "Model Town Block C",
                "city": "Lahore",
                "idempotency_key": "idem-p7-track-001",
            },
        ).json()["order"]

        # Customer history shows order
        my_orders = client.get("/api/orders/my")
        assert my_orders.status_code == 200
        assert my_orders.json()["total"] == 1

        # Printable invoice renders for owner
        inv = client.get(f"/orders/{order['order_number']}/invoice")
        assert inv.status_code == 200
        assert f"INV-{order['order_number']}" in inv.text

        # Logout -> tracking without phone fails (403); with phone succeeds (200)
        client.post("/api/customers/logout")
        assert client.get(f"/api/orders/track/{order['order_number']}").status_code == 403
        track_ok = client.get(
            f"/api/orders/track/{order['order_number']}",
            params={"phone": "03005556677"},
        )
        assert track_ok.status_code == 200
        assert track_ok.json()["order"]["order_status"] == "pending"

        # Staff transitions: invalid jump pending -> delivered fails (422)
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)
        bad_jump = client.patch(
            f"/api/orders/{order['id']}/status",
            json={"status": "delivered"},
        )
        assert bad_jump.status_code == 422

        # Valid transitions: pending -> confirmed -> preparing
        assert (
            client.patch(
                f"/api/orders/{order['id']}/status",
                json={"status": "confirmed", "note": "Accepted by cashier"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/orders/{order['id']}/status",
                json={"status": "preparing"},
            ).status_code
            == 200
        )


def test_customer_cancellation_restores_stock(tmp_path: Path) -> None:
    """Cancelling a pending order restores product stock atomically."""
    client, settings = _make_client(tmp_path)
    with client:
        _, prod_id = _setup_admin_and_product(client, settings)
        client.post(
            "/api/customers/register",
            json={
                "full_name": "Nadia Ali",
                "email": "nadia@example.com",
                "phone": "03007778899",
                "password": "Password123!",
            },
        )
        client.post(
            "/api/customers/login",
            json={"email": "nadia@example.com", "password": "Password123!"},
        )
        client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 2})
        order = client.post(
            "/api/checkout",
            json={
                "full_name": "Nadia Ali",
                "phone": "03007778899",
                "email": "nadia@example.com",
                "delivery_address": "Johar Town",
                "city": "Lahore",
                "idempotency_key": "idem-p7-cancel-001",
            },
        ).json()["order"]

        assert client.get(f"/api/products/{prod_id}").json()["item"]["stock_quantity"] == 8

        cancelled = client.post(
            f"/api/orders/{order['id']}/cancel",
            json={"reason": "Changed mind"},
        )
        assert cancelled.status_code == 200
        assert cancelled.json()["order"]["order_status"] == "cancelled"
        assert client.get(f"/api/products/{prod_id}").json()["item"]["stock_quantity"] == 10


def test_payment_bank_transfer_gateway_webhook_and_refund(tmp_path: Path) -> None:
    """Manual bank transfer, gateway awaiting_configuration, signed webhook, and refund work."""
    client, settings = _make_client(tmp_path)
    with client:
        admin_token, prod_id = _setup_admin_and_product(client, settings)

        # Place Manual Bank Transfer order
        client.post("/api/cart/items", json={"product_id": prod_id, "quantity": 1})
        order = client.post(
            "/api/checkout",
            json={
                "full_name": "Faisal Khan",
                "phone": "03004445566",
                "email": "faisal@example.com",
                "delivery_address": "DHA Phase 6",
                "city": "Lahore",
                "payment_method": "manual_bank_transfer",
                "idempotency_key": "idem-p7-pay-001",
            },
        ).json()["order"]

        # Gateway initiation honestly reports awaiting_configuration when unconfigured
        gw = client.post(f"/api/payments/orders/{order['id']}/gateway/initiate")
        assert gw.status_code == 200
        assert gw.json()["configured"] is False
        assert gw.json()["status"] == "awaiting_configuration"

        # Submit bank transfer reference
        bt = client.post(
            f"/api/payments/orders/{order['id']}/bank-transfer",
            json={"reference": "IBFT-99887766", "notes": "Meezan Bank"},
        )
        assert bt.status_code == 200
        pay_id = bt.json()["payment"]["id"]
        assert bt.json()["payment"]["status"] == "pending_verification"

        # Signed webhook rejects invalid signature (401)
        bad_wh = client.post(
            "/api/payments/webhook",
            json={
                "order_number": order["order_number"],
                "amount_pkr": order["total_pkr"],
                "currency": "PKR",
                "reference": "GW-123",
                "status": "paid",
            },
            headers={"X-Signature": "invalid-sig"},
        )
        assert bad_wh.status_code == 401

        # Signed webhook with valid HMAC marks PAID
        wh_payload = json.dumps(
            {
                "order_number": order["order_number"],
                "amount_pkr": order["total_pkr"],
                "currency": "PKR",
                "reference": "GW-123",
                "status": "paid",
            }
        ).encode("utf-8")
        sig = hmac.new(
            settings.payment_webhook_secret.encode("utf-8"),
            wh_payload,
            hashlib.sha256,
        ).hexdigest()
        good_wh = client.post(
            "/api/payments/webhook",
            content=wh_payload,
            headers={"Content-Type": "application/json", "X-Signature": sig},
        )
        assert good_wh.status_code == 200
        assert good_wh.json()["payment"]["status"] == "paid"

        # Admin refund tracking
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)
        refund = client.post(
            f"/api/payments/{pay_id}/refund",
            json={"amount_pkr": order["total_pkr"], "reason": "Customer requested refund"},
        )
        assert refund.status_code == 200
        assert refund.json()["payment"]["status"] == "refunded"
