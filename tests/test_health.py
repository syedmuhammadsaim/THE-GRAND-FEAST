"""Phase 1 tests: application startup, health endpoints, security headers, and data isolation."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import DATA_COLLECTIONS, Settings
from app.main import create_app


def _make_test_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_env="testing",
        app_debug=True,
        data_dir=str(tmp_path / "data"),
        upload_dir=str(tmp_path / "uploads"),
    )
    app = create_app(settings=settings)
    return TestClient(app)


def test_root_endpoint(tmp_path: Path) -> None:
    """Root endpoint returns application metadata and running status."""
    with _make_test_client(tmp_path) as client:
        response = client.get("/")
        assert response.status_code == 200
        payload = response.json()
        assert payload["app"] == "THE GRAND FEAST"
        assert payload["tagline"] == "One Destination. Every Craving."
        assert payload["status"] == "running"


def test_health_endpoints(tmp_path: Path) -> None:
    """Health endpoints return 200 OK with JSON storage indicator."""
    with _make_test_client(tmp_path) as client:
        for path in ("/health", "/api/health"):
            response = client.get(path)
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"
            assert data["app_name"] == "THE GRAND FEAST"
            assert data["storage_backend"] == "json-file-storage"
            assert "timestamp" in data


def test_security_headers_present(tmp_path: Path) -> None:
    """Security headers are attached to responses."""
    with _make_test_client(tmp_path) as client:
        response = client.get("/health")
        assert response.headers.get("X-Content-Type-Options") == "nosniff"
        assert response.headers.get("X-Frame-Options") == "DENY"
        assert response.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


def test_data_directory_not_publicly_exposed(tmp_path: Path) -> None:
    """Server-side JSON data directory must never be exposed via public routes."""
    with _make_test_client(tmp_path) as client:
        for path in ("/data", "/data/customers", "/.env"):
            response = client.get(path)
            assert response.status_code == 404


def test_data_directories_created_on_startup(tmp_path: Path) -> None:
    """All JSON storage collection directories are initialized on startup."""
    with _make_test_client(tmp_path):
        for collection in DATA_COLLECTIONS:
            assert (tmp_path / "data" / collection).is_dir()
