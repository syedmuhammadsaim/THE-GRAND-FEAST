"""Phase 4 tests: customer registration, login, sessions, CSRF, rate limiting, reset, addresses."""

import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.security import auth_rate_limiter
from app.main import create_app
from app.services.customer_auth_service import CustomerAuthService


def _make_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    auth_rate_limiter._attempts.clear()
    settings = Settings(
        app_env="testing",
        app_debug=True,
        secret_key="test-secret-key-for-phase-4-customer-auth",
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    return TestClient(create_app(settings=settings)), settings


def test_register_login_me_and_logout_flow(tmp_path: Path) -> None:
    """Full customer auth lifecycle persists in JSON and never exposes password hashes."""
    client, settings = _make_client(tmp_path)
    with client:
        # Unauthenticated /me fails
        assert client.get("/api/customers/me").status_code == 401

        # Register
        reg = client.post(
            "/api/customers/register",
            json={
                "full_name": "Ayesha Khan",
                "email": "Ayesha@Example.com",
                "phone": "03001234567",
                "password": "StrongPassword123!",
            },
        )
        assert reg.status_code == 201
        reg_data = reg.json()["customer"]
        assert reg_data["email"] == "ayesha@example.com"
        assert "password_hash" not in reg_data

        # Duplicate email rejected
        dup = client.post(
            "/api/customers/register",
            json={
                "full_name": "Ayesha Khan",
                "email": "ayesha@example.com",
                "phone": "03001234567",
                "password": "StrongPassword123!",
            },
        )
        assert dup.status_code == 409

        # Verify password hash stored in JSON (not plaintext)
        raw_json = (tmp_path / "data" / "customers" / "records.json").read_text(encoding="utf-8")
        assert "StrongPassword123!" not in raw_json
        assert "pbkdf2_sha256$" in raw_json

        # Login sets HttpOnly cookie
        login = client.post(
            "/api/customers/login",
            json={"email": "ayesha@example.com", "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        assert settings.session_cookie_name in client.cookies

        # Authenticated /me succeeds
        me = client.get("/api/customers/me")
        assert me.status_code == 200
        assert me.json()["full_name"] == "Ayesha Khan"
        assert "password_hash" not in me.json()

        # Logout revokes session
        logout = client.post("/api/customers/logout")
        assert logout.status_code == 200
        assert client.get("/api/customers/me").status_code == 401


def test_profile_change_password_and_addresses(tmp_path: Path) -> None:
    """Customer can update profile, change password, and manage multiple addresses."""
    client, _ = _make_client(tmp_path)
    with client:
        client.post(
            "/api/customers/register",
            json={
                "full_name": "Bilal Ahmed",
                "email": "bilal@example.com",
                "phone": "03017654321",
                "password": "OldPassword123!",
            },
        )
        client.post(
            "/api/customers/login",
            json={"email": "bilal@example.com", "password": "OldPassword123!"},
        )

        # Update profile
        prof = client.patch(
            "/api/customers/me",
            json={"full_name": "Bilal Ahmad", "phone": "03211112222"},
        )
        assert prof.status_code == 200
        assert prof.json()["customer"]["full_name"] == "Bilal Ahmad"

        # Add two addresses
        a1 = client.post(
            "/api/customers/addresses",
            json={
                "label": "Home",
                "street_address": "House 14, Street 6",
                "area": "Gulberg III",
                "city": "Lahore",
                "is_default": False,
            },
        )
        assert a1.status_code == 201
        addr1_id = a1.json()["addresses"][0]["id"]
        assert a1.json()["addresses"][0]["is_default"] is True

        a2 = client.post(
            "/api/customers/addresses",
            json={
                "label": "Office",
                "street_address": "Suite 204, Main Blvd",
                "area": "DHA Phase 5",
                "city": "Lahore",
                "is_default": True,
            },
        )
        assert a2.status_code == 201
        addrs = a2.json()["addresses"]
        assert len(addrs) == 2
        assert addrs[0]["is_default"] is False
        assert addrs[1]["is_default"] is True

        # Delete first address
        d1 = client.delete(f"/api/customers/addresses/{addr1_id}")
        assert d1.status_code == 200
        assert len(d1.json()["addresses"]) == 1

        # Change password
        bad_cp = client.post(
            "/api/customers/change-password",
            json={"current_password": "WrongPassword", "new_password": "NewPassword123!"},
        )
        assert bad_cp.status_code == 401

        good_cp = client.post(
            "/api/customers/change-password",
            json={"current_password": "OldPassword123!", "new_password": "NewPassword123!"},
        )
        assert good_cp.status_code == 200

        # Login with new password works
        client.post("/api/customers/logout")
        relogin = client.post(
            "/api/customers/login",
            json={"email": "bilal@example.com", "password": "NewPassword123!"},
        )
        assert relogin.status_code == 200


def test_password_reset_token_and_session_revocation(tmp_path: Path) -> None:
    """Password reset token works once, revokes old sessions, and rejects reuse."""
    client, settings = _make_client(tmp_path)
    with client:
        client.post(
            "/api/customers/register",
            json={
                "full_name": "Sara Ali",
                "email": "sara@example.com",
                "phone": "03331112233",
                "password": "InitialPassword1!",
            },
        )
        client.post(
            "/api/customers/login",
            json={"email": "sara@example.com", "password": "InitialPassword1!"},
        )
        assert client.get("/api/customers/me").status_code == 200

        # Generate reset token via service (as email dispatcher would receive it)
        svc = CustomerAuthService(settings)
        raw_token = svc.request_password_reset("sara@example.com", client_ip="127.0.0.1")
        assert raw_token is not None

        # Complete reset via API
        res = client.post(
            "/api/customers/reset-password",
            json={"token": raw_token, "new_password": "ResetPassword99!"},
        )
        assert res.status_code == 200

        # Old session must now be revoked
        assert client.get("/api/customers/me").status_code == 401

        # Reusing the same token must fail
        reuse = client.post(
            "/api/customers/reset-password",
            json={"token": raw_token, "new_password": "AnotherPassword99!"},
        )
        assert reuse.status_code == 422


def test_login_rate_limiting(tmp_path: Path) -> None:
    """Repeated failed logins trigger 429 rate limiting."""
    client, _ = _make_client(tmp_path)
    with client:
        for _ in range(5):
            r = client.post(
                "/api/customers/login",
                json={"email": "nobody@example.com", "password": "bad"},
            )
            assert r.status_code == 401

        blocked = client.post(
            "/api/customers/login",
            json={"email": "nobody@example.com", "password": "bad"},
        )
        assert blocked.status_code == 429


def test_web_account_pages_and_csrf_protection(tmp_path: Path) -> None:
    """Browser auth pages render and reject invalid CSRF tokens."""
    client, _ = _make_client(tmp_path)
    with client:
        login_page = client.get("/account/login")
        assert login_page.status_code == 200
        assert "Customer Sign In" in login_page.text

        reg_page = client.get("/account/register")
        assert reg_page.status_code == 200
        match = re.search(r'name="csrf_token" value="([^"]+)"', reg_page.text)
        assert match is not None
        csrf_token = match.group(1)

        # Invalid CSRF rejected
        bad_reg = client.post(
            "/account/register",
            data={
                "full_name": "Test User",
                "email": "csrf@example.com",
                "phone": "03009998877",
                "password": "Password123!",
                "csrf_token": "invalid-token",
            },
        )
        assert bad_reg.status_code == 400

        # Valid CSRF registers user
        good_reg = client.post(
            "/account/register",
            data={
                "full_name": "Test User",
                "email": "csrf@example.com",
                "phone": "03009998877",
                "password": "Password123!",
                "csrf_token": csrf_token,
            },
        )
        assert good_reg.status_code == 200
        assert "Account created successfully" in good_reg.text
