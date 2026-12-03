"""Phase 10 tests: delivery areas, rider assignments, RBAC isolation, and notifications."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.permissions import UserRole
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.models.notification import NotificationDeliveryStatus
from app.services.notification_service import NotificationService
from app.services.staff_auth_service import StaffAuthService


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    auth_rate_limiter._attempts.clear()
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-10-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_delivery_areas_assignment_and_rider_isolation(tmp_path: Path) -> None:
    """Riders see assigned deliveries without financial info and cannot access admin/payments."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        admin = staff_svc.create_staff(
            full_name="Admin P10",
            email="adm_p10@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        rider1 = staff_svc.create_staff(
            full_name="Rider One",
            email="rider1@grandfeast.test",
            password="RiderPassword123!",
            role=UserRole.DELIVERY_STAFF,
            actor=admin,
        )
        staff_svc.create_staff(
            full_name="Rider Two",
            email="rider2@grandfeast.test",
            password="RiderPassword123!",
            role=UserRole.DELIVERY_STAFF,
            actor=admin,
        )

        # Admin sets up delivery area, product, and advances order to ready_for_pickup
        client.post(
            "/api/admin/auth/login",
            json={"email": "adm_p10@grandfeast.test", "password": "AdminPassword123!"},
        )
        area = client.post(
            "/api/delivery/areas",
            json={
                "name": "Gulberg III",
                "city": "Lahore",
                "delivery_charge_pkr": 150,
                "min_order_pkr": 1000,
                "estimated_minutes": 35,
            },
        )
        assert area.status_code == 201
        assert len(client.get("/api/delivery/areas").json()["items"]) == 1

        cat = client.post("/api/categories", json={"name": "Sandwiches"}).json()["item"]
        prod = client.post(
            "/api/products",
            json={
                "name": "Club Sandwich",
                "category_id": cat["id"],
                "regular_price_pkr": 850,
                "stock_quantity": 20,
            },
        ).json()["item"]

        client.post("/api/cart/items", json={"product_id": prod["id"], "quantity": 1})
        order = client.post(
            "/api/checkout",
            json={
                "full_name": "Kamran",
                "phone": "03001112244",
                "email": "kamran@example.com",
                "delivery_address": "House 9, Gulberg III",
                "city": "Lahore",
                "idempotency_key": "idem-p10-del-001",
            },
        ).json()["order"]

        for st in ("confirmed", "preparing", "ready_for_pickup"):
            client.patch(f"/api/orders/{order['id']}/status", json={"status": st})

        assign = client.post(
            f"/api/delivery/orders/{order['id']}/assign",
            json={"rider_staff_id": rider1.id},
        )
        assert assign.status_code == 200
        client.post("/api/admin/auth/logout")

        # Rider Two cannot update Rider One's order (403)
        client.post(
            "/api/admin/auth/login",
            json={"email": "rider2@grandfeast.test", "password": "RiderPassword123!"},
        )
        other = client.patch(
            f"/api/delivery/orders/{order['id']}/status",
            json={"status": "out_for_delivery"},
        )
        assert other.status_code == 403
        client.post("/api/admin/auth/logout")

        # Rider One logs in -> sees assignment, cannot access financial/admin routes
        client.post(
            "/api/admin/auth/login",
            json={"email": "rider1@grandfeast.test", "password": "RiderPassword123!"},
        )
        assert client.get("/api/payments").status_code == 403
        assert client.get("/api/admin/dashboard").status_code == 403
        assert client.get("/delivery").status_code == 200

        assigned = client.get("/api/delivery/assigned").json()
        assert len(assigned["active"]) == 1
        assert "total_pkr" not in assigned["active"][0]

        # Rider dispatches and completes delivery
        assert (
            client.patch(
                f"/api/delivery/orders/{order['id']}/status",
                json={"status": "out_for_delivery"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/delivery/orders/{order['id']}/status",
                json={"status": "delivered"},
            ).status_code
            == 200
        )
        after = client.get("/api/delivery/assigned").json()
        assert len(after["active"]) == 0
        assert len(after["history"]) == 1


def test_notifications_honest_smtp_and_in_app(tmp_path: Path) -> None:
    """In-app notifications persist and unconfigured SMTP records NOT_CONFIGURED."""
    client, settings = _make_client(tmp_path)
    with client:
        reg = client.post(
            "/api/customers/register",
            json={
                "full_name": "Hira",
                "email": "hira@example.com",
                "phone": "03009991122",
                "password": "Password123!",
            },
        )
        cust_id = reg.json()["customer"]["id"]
        client.post(
            "/api/customers/login",
            json={"email": "hira@example.com", "password": "Password123!"},
        )

        ntf_svc = NotificationService(settings)
        in_app = ntf_svc.send_in_app(
            recipient=cust_id,
            recipient_role="customer",
            event_type="order_confirmed",
            subject="Order Confirmed",
            message="Your order is being prepared.",
        )
        email_rec = ntf_svc.send_email(
            to_email="hira@example.com",
            event_type="order_confirmed",
            subject="Order Confirmed",
            message="Your order is being prepared.",
        )
        assert email_rec.delivery_status == NotificationDeliveryStatus.NOT_CONFIGURED

        my_ntfs = client.get("/api/notifications/my").json()
        assert my_ntfs["total"] == 1
        assert my_ntfs["items"][0]["is_read"] is False

        mark = client.patch(f"/api/notifications/{in_app.id}/read")
        assert mark.status_code == 200
        assert mark.json()["item"]["is_read"] is True
