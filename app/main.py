"""FastAPI application factory and entrypoint."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.admin.routes import router as admin_api_router
from app.api.admin.web import router as admin_web_router
from app.api.catalog import router as catalog_router
from app.api.content import router as content_router
from app.api.customer.routes import router as customer_api_router
from app.api.customer.web import router as customer_web_router
from app.api.delivery.routes import router as delivery_api_router
from app.api.delivery.web import router as delivery_web_router
from app.api.health import router as health_router
from app.api.inventory import router as inventory_router
from app.api.kitchen.routes import router as kitchen_api_router
from app.api.kitchen.web import router as kitchen_web_router
from app.api.notifications.routes import router as notifications_api_router
from app.api.orders.cart import router as cart_api_router
from app.api.orders.checkout import router as checkout_api_router
from app.api.orders.routes import router as orders_api_router
from app.api.orders.web import router as orders_web_router
from app.api.payments.routes import router as payments_api_router
from app.api.public import router as public_router
from app.api.reports import router as reports_api_router
from app.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.middleware import RequestLoggingMiddleware, SecurityHeadersMiddleware
from app.storage.registry import StorageManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize runtime directories and log application lifecycle events."""
    settings: Settings = app.state.settings
    logger = logging.getLogger("the_grand_feast")
    settings.ensure_directories()
    StorageManager(settings.data_path).initialize_collections()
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

    # Routers (health & API & account routes before catch-all public legal slug)
    app.include_router(health_router)
    app.include_router(admin_api_router)
    app.include_router(admin_web_router)
    app.include_router(catalog_router)
    app.include_router(content_router)
    app.include_router(inventory_router)
    app.include_router(kitchen_api_router)
    app.include_router(kitchen_web_router)
    app.include_router(delivery_api_router)
    app.include_router(delivery_web_router)
    app.include_router(notifications_api_router)
    app.include_router(reports_api_router)
    app.include_router(customer_api_router)
    app.include_router(customer_web_router)
    app.include_router(cart_api_router)
    app.include_router(checkout_api_router)
    app.include_router(orders_api_router)
    app.include_router(payments_api_router)
    app.include_router(orders_web_router)
    app.include_router(public_router)

    return app


app = create_app()
