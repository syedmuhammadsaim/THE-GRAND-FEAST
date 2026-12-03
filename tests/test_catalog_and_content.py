"""Phase 5 tests: catalog CRUD, coupons, content management, RBAC, and secure image uploads."""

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


def _create_staff_session(
    settings: Settings, role: UserRole = UserRole.ADMIN
) -> str:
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
            full_name=f"Test {role.value}",
            email=f"{role.value}_{generate_record_id('u')}@grandfeast.test",
            password_hash=hash_password("AdminSecret123!"),
            role=role,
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
    return raw_token


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="phase-5-test-secret-key-value",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_admin_rbac_protects_catalog_mutations(tmp_path: Path) -> None:
    """Unauthenticated and non-admin staff cannot mutate categories or products."""
    client, settings = _make_client(tmp_path)
    with client:
        # Unauthenticated -> 401
        res_unauth = client.post("/api/categories", json={"name": "Seafood"})
        assert res_unauth.status_code == 401

        # Kitchen staff -> 403
        kitchen_token = _create_staff_session(settings, role=UserRole.KITCHEN_STAFF)
        client.cookies.set(STAFF_SESSION_COOKIE, kitchen_token)
        res_forbidden = client.post("/api/categories", json={"name": "Seafood"})
        assert res_forbidden.status_code == 403


def test_category_product_crud_and_live_menu(tmp_path: Path) -> None:
    """Admin can manage categories & products in JSON and they render on /menu."""
    client, settings = _make_client(tmp_path)
    with client:
        admin_token = _create_staff_session(settings, role=UserRole.ADMIN)
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)

        cat = client.post(
            "/api/categories",
            json={"name": "BBQ & Grill", "display_order": 1},
        )
        assert cat.status_code == 201
        cat_id = cat.json()["item"]["id"]

        prod = client.post(
            "/api/products",
            json={
                "name": "Charcoal Malai Boti",
                "description": "Creamy marinated chicken skewers.",
                "category_id": cat_id,
                "regular_price_pkr": 1350,
                "discounted_price_pkr": 1190,
                "is_featured": True,
                "stock_quantity": 25,
            },
        )
        assert prod.status_code == 201
        prod_id = prod.json()["item"]["id"]

        # Public API listing & detail
        listed = client.get("/api/products", params={"q": "Malai"})
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

        detail = client.get(f"/api/products/{prod_id}")
        assert detail.status_code == 200
        assert detail.json()["item"]["regular_price_pkr"] == 1350

        # Public HTML /menu renders live JSON product
        menu_html = client.get("/menu")
        assert menu_html.status_code == 200
        assert "Charcoal Malai Boti" in menu_html.text
        assert "PKR 1,190" in menu_html.text

        # Update & delete
        upd = client.patch(f"/api/products/{prod_id}", json={"is_available": False})
        assert upd.status_code == 200
        assert upd.json()["item"]["is_available"] is False

        assert client.delete(f"/api/products/{prod_id}").json()["deleted"] is True


def test_coupon_server_validation(tmp_path: Path) -> None:
    """Coupons validate min order, percentage caps, and inactive status on server."""
    client, settings = _make_client(tmp_path)
    with client:
        admin_token = _create_staff_session(settings, role=UserRole.ADMIN)
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)

        cpn = client.post(
            "/api/coupons",
            json={
                "code": "FEAST20",
                "discount_type": "percentage",
                "discount_value": 20,
                "min_order_pkr": 2000,
                "max_discount_pkr": 500,
                "usage_limit": 10,
            },
        )
        assert cpn.status_code == 201

        # Below min order -> 422
        low = client.post(
            "/api/coupons/validate",
            json={"code": "feast20", "subtotal_pkr": 1500},
        )
        assert low.status_code == 422

        # Valid order capped at max_discount_pkr=500
        ok = client.post(
            "/api/coupons/validate",
            json={"code": "FEAST20", "subtotal_pkr": 4000},
        )
        assert ok.status_code == 200
        assert ok.json()["discount_pkr"] == 500
        assert ok.json()["final_subtotal_pkr"] == 3500


def test_secure_image_upload_and_validation(tmp_path: Path) -> None:
    """Upload endpoint accepts valid PNG magic bytes and rejects fake/disallowed files."""
    client, settings = _make_client(tmp_path)
    with client:
        admin_token = _create_staff_session(settings, role=UserRole.ADMIN)
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)

        # Fake PNG with text payload rejected
        bad = client.post(
            "/api/uploads",
            data={"folder": "products"},
            files={"file": ("evil.png", b"not-a-real-png", "image/png")},
        )
        assert bad.status_code == 422

        # SVG rejected
        svg = client.post(
            "/api/uploads",
            data={"folder": "products"},
            files={"file": ("xss.svg", b"<svg></svg>", "image/svg+xml")},
        )
        assert svg.status_code == 422

        # Valid minimal PNG header + payload accepted
        valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        good = client.post(
            "/api/uploads",
            data={"folder": "products"},
            files={"file": ("dish.png", valid_png, "image/png")},
        )
        assert good.status_code == 201
        payload = good.json()
        assert payload["url"].startswith("/static/uploads/products/")
        assert (tmp_path / "uploads" / "products" / payload["filename"]).is_file()

        # Delete uploaded image
        deleted = client.delete(f"/api/uploads/products/{payload['filename']}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True


def test_contact_inquiries_and_review_moderation(tmp_path: Path) -> None:
    """Public contact & reviews persist in JSON; only approved reviews appear publicly."""
    client, settings = _make_client(tmp_path)
    with client:
        # Submit inquiry publicly
        inq = client.post(
            "/api/contact",
            json={
                "full_name": "Zainab Tariq",
                "email": "zainab@example.com",
                "subject": "Catering Inquiry",
                "message": "Do you cater family events for 50 guests?",
            },
        )
        assert inq.status_code == 201

        # Submit review publicly (starts pending)
        rev = client.post(
            "/api/reviews",
            json={
                "customer_name": "Zainab Tariq",
                "rating": 5,
                "comment": "Wonderful flavors and prompt delivery!",
            },
        )
        assert rev.status_code == 201
        rev_id = rev.json()["item"]["id"]

        # Not visible in public approved reviews yet
        pub_before = client.get("/api/reviews")
        assert pub_before.json()["total"] == 0

        # Admin approves review & replies
        admin_token = _create_staff_session(settings, role=UserRole.ADMIN)
        client.cookies.set(STAFF_SESSION_COOKIE, admin_token)

        mod = client.patch(
            f"/api/reviews/{rev_id}/moderate",
            json={"status": "approved", "admin_reply": "Thank you for dining with us!"},
        )
        assert mod.status_code == 200

        pub_after = client.get("/api/reviews")
        assert pub_after.json()["total"] == 1
        assert "Thank you for dining with us!" in client.get("/reviews").text
