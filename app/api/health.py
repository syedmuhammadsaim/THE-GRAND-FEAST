"""Health check endpoints for monitoring and deployment verification."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.config import Settings
from app.dependencies import get_app_settings

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    app_name: str
    tagline: str
    version: str
    environment: str
    storage_backend: str
    timestamp: str


@router.get("/health", response_model=HealthResponse, summary="Application health check")
@router.get("/api/health", response_model=HealthResponse, summary="API health check")
async def health_check(settings: Settings = Depends(get_app_settings)) -> HealthResponse:
    """Return service health status without exposing sensitive configuration."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        tagline=settings.app_tagline,
        version=settings.app_version,
        environment=settings.app_env,
        storage_backend="json-file-storage",
        timestamp=datetime.now(UTC).isoformat(),
    )
