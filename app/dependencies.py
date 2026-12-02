"""Shared FastAPI dependencies."""

from fastapi import Depends

from app.config import Settings, get_settings
from app.storage.registry import StorageManager


def get_app_settings() -> Settings:
    """Provide application settings dependency."""
    return get_settings()


def get_storage_manager(settings: Settings = Depends(get_app_settings)) -> StorageManager:
    """Provide StorageManager bound to the configured JSON data path."""
    return StorageManager(settings.data_path)
