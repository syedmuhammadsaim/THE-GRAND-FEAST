"""Application configuration powered by Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_COLLECTIONS: tuple[str, ...] = (
    "customers",
    "staff",
    "products",
    "categories",
    "orders",
    "payments",
    "inventory",
    "coupons",
    "deals",
    "reviews",
    "blogs",
    "inquiries",
    "gallery",
    "notifications",
    "settings",
    "audit_logs",
    "backups",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "THE GRAND FEAST"
    app_tagline: str = "One Destination. Every Craving."
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "testing"] = "development"
    app_debug: bool = True

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # Security
    secret_key: str = Field(
        default="change-me-to-a-strong-random-secret-key-in-production",
        min_length=16,
    )
    session_cookie_name: str = "tgf_session"
    session_expire_minutes: int = 1440

    # Storage (JSON-only, no database)
    data_dir: str = "data"
    upload_dir: str = "app/static/uploads"
    max_upload_size_mb: int = 5

    # Logging
    log_level: str = "INFO"

    # External integrations (optional)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    whatsapp_business_number: str = ""
    payment_provider: str = ""
    payment_public_key: str = ""
    payment_secret_key: str = ""
    payment_webhook_secret: str = ""

    @property
    def base_path(self) -> Path:
        """Return project root directory."""
        return BASE_DIR

    @property
    def data_path(self) -> Path:
        """Return resolved server-side JSON data directory."""
        path = Path(self.data_dir)
        return path if path.is_absolute() else BASE_DIR / path

    @property
    def upload_path(self) -> Path:
        """Return resolved upload directory."""
        path = Path(self.upload_dir)
        return path if path.is_absolute() else BASE_DIR / path

    @property
    def static_path(self) -> Path:
        """Return static files directory."""
        return BASE_DIR / "app" / "static"

    @property
    def templates_path(self) -> Path:
        """Return Jinja2 templates directory."""
        return BASE_DIR / "app" / "templates"

    def ensure_directories(self) -> None:
        """Ensure required runtime directories exist without overwriting any existing data."""
        self.data_path.mkdir(parents=True, exist_ok=True)
        for collection in DATA_COLLECTIONS:
            (self.data_path / collection).mkdir(parents=True, exist_ok=True)
        self.upload_path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
