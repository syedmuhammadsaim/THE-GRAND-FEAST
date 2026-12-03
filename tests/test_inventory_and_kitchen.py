"""Phase 9 tests: inventory stock adjustments, low-stock alerts, kitchen workflow, WebSockets."""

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
        secret_key="phase-9-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_inventory_adjustments_ingredients_and_alerts(tmp_path: Path) -> None:
    """Inventory supports atomic stock adjustments, ingredient tracking, and low-stock alerts."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        staff_svc.create_staff(
            full_name="Manager",
            email="mgr_p9@grandfeast.test",
            password="ManagerPassword123!",
            role=UserRole.MANAGER,
        )
        client.post(
            "/api/admin/auth/login",
            json={"email": "mgr_p9@grandfeast.test", "password": "ManagerPassword123!"},
        )
        cat = client.post("/api/categories", json={"name": "Burgers"}).json()["item"]
        prod = client.post(
            "/api/products",
            json={
                "name": "Grand Zinger",
                "category_id": cat["id"],
                "regular_price_pkr": 750,
                "stock_quantity": 15,
                "low_stock_threshold": 10,
            },
        ).json()["item"]

        # Adjust stock down by 6 -> 9 (triggers low stock alert!)
        adj = client.post(
            f"/api/inventory/products/{prod['id']}/adjust",
            json={"delta": -6, "reason": "Kitchen prep waste"},
        )
        assert adj.status_code == 200
        assert adj.json()["product_stock"] == 9

        # Cannot adjust below 0
        bad_adj = client.post(
            f"/api/inventory/products/{prod['id']}/adjust",
            json={"delta": -20, "reason": "Invalid"},
        )
        assert bad_adj.status_code == 422

        # Create low-stock ingredient
        ing = client.post(
            "/api/inventory/ingredients",
            json={
                "name": "Basmati Rice",
                "unit": "kg",
                "quantity": 4.0,
                "low_stock_threshold": 5.0,
            },
        )
        assert ing.status_code == 201

        alerts = client.get("/api/inventory/alerts").json()
        assert len(alerts["products"]) == 1
        assert len(alerts["ingredients"]) == 1
        assert client.get("/api/inventory/adjustments").json()["total"] == 1


def test_kitchen_workflow_rbac_and_websocket(tmp_path: Path) -> None:
    """Kitchen staff can manage kitchen queues & WebSockets, but cannot access admin APIs."""
    client, settings = _make_client(tmp_path)
    with client:
        staff_svc = StaffAuthService(settings)
        admin = staff_svc.create_staff(
            full_name="Admin P9",
            email="adm_p9@grandfeast.test",
            password="AdminPassword123!",
            role=UserRole.ADMIN,
        )
        staff_svc.create_staff(
            full_name="Chef P9",
            email="chef_p9@grandfeast.test",
            password="ChefPassword123!",
            role=UserRole.KITCHEN_STAFF,
            actor=admin,
        )
        staff_svc.create_staff(
            full_name="Rider P9",
            email="rider_p9@grandfeast.test",
            password="RiderPassword123!",
            role=UserRole.DELIVERY_STAFF,
            actor=admin,
        )

        # Admin creates product & guest places an order
        client.post(
            "/api/admin/auth/login",
            json={"email": "adm_p9@grandfeast.test", "password": "AdminPassword123!"},
        )
        cat = client.post("/api/categories", json={"name": "Pasta"}).json()["item"]
        prod = client.post(
            "/api/products",
            json={
                "name": "Alfredo Pasta",
                "category_id": cat["id"],
                "regular_price_pkr": 1250,
                "stock_quantity": 20,
            },
        ).json()["item"]
        client.post("/api/admin/auth/logout")

        client.post("/api/cart/items", json={"product_id": prod["id"], "quantity": 1})
        order = client.post(
            "/api/checkout",
            json={
                "full_name": "Omar",
                "phone": "03001112233",
                "email": "omar@example.com",
                "delivery_address": "Street 5",
                "city": "Lahore",
                "order_notes": "Extra parmesan",
                "idempotency_key": "idem-p9-kitchen-001",
            },
        ).json()["order"]

        # Delivery staff cannot access kitchen (403)
        client.post(
            "/api/admin/auth/login",
            json={"email": "rider_p9@grandfeast.test", "password": "RiderPassword123!"},
        )
        assert client.get("/api/kitchen/orders").status_code == 403
        client.post("/api/admin/auth/logout")

        # Kitchen staff accesses /kitchen and advances order
        client.post(
            "/api/admin/auth/login",
            json={"email": "chef_p9@grandfeast.test", "password": "ChefPassword123!"},
        )
        assert client.get("/api/admin/dashboard").status_code == 403
        assert client.get("/kitchen").status_code == 200

        board = client.get("/api/kitchen/orders").json()["board"]
        assert len(board["new_orders"]) == 1

        # Toggle priority & advance through Confirmed -> Preparing -> Ready
        assert (
            client.patch(
                f"/api/kitchen/orders/{order['id']}/priority",
                json={"is_priority": True},
            ).status_code
            == 200
        )
        for st in ("confirmed", "preparing", "ready_for_pickup"):
            assert (
                client.patch(
                    f"/api/kitchen/orders/{order['id']}/status",
                    json={"status": st},
                ).status_code
                == 200
            )

        # Kitchen cannot mark delivered directly
        bad = client.patch(
            f"/api/kitchen/orders/{order['id']}/status",
            json={"status": "delivered"},
        )
        assert bad.status_code == 422

        # WebSocket connection connects cleanly
        with client.websocket_connect("/ws/kitchen") as ws:
            ws.send_text("ping")
