"""FastAPI application factory and entrypoint."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.middleware import RequestLoggingMiddleware, SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize runtime directories and log application lifecycle events."""
    settings: Settings = app.state.settings
    logger = logging.getLogger("the_grand_feast")
    settings.ensure_directories()
    logger.info(
        "Starting %s v%s (%s) | JSON storage root: %s",
        settings.app_name,
        settings.app_version,
        settings.app_env,
        settings.data_path,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the FastAPI application."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.log_level,
        log_dir=resolved_settings.base_path / "logs"
        if resolved_settings.app_env != "testing"
        else None,
    )
    resolved_settings.ensure_directories()

    app = FastAPI(
        title=resolved_settings.app_name,
        description=f"{resolved_settings.app_tagline} — Restaurant Website & Management System",
        version=resolved_settings.app_version,
        docs_url="/docs" if resolved_settings.app_debug else None,
        redoc_url="/redoc" if resolved_settings.app_debug else None,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    # Middleware
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLoggingMiddleware)

    # Exception handlers
    register_exception_handlers(app)

    # Mount static files ONLY (never mount data/ or private configuration directories)
    if resolved_settings.static_path.exists():
        app.mount(
            "/static",
            StaticFiles(directory=str(resolved_settings.static_path)),
            name="static",
        )

    # Routers
    app.include_router(health_router)

    @app.get("/", include_in_schema=False)
    async def root() -> JSONResponse:
        return JSONResponse(
            content={
                "app": resolved_settings.app_name,
                "tagline": resolved_settings.app_tagline,
                "version": resolved_settings.app_version,
                "status": "running",
                "health": "/health",
                "docs": "/docs" if resolved_settings.app_debug else None,
            }
        )

    return app


app = create_app()
