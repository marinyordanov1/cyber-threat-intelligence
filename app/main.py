"""Application factory for the Defensive Threat Dashboard."""

from __future__ import annotations

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import router
from app.clients.otx import OtxClient
from app.clients.sample_feed import SampleFeedClient
from app.core.config import BASE_DIR, Settings, get_settings
from app.core.exceptions import ThreatDashboardError
from app.core.logging import configure_logging
from app.db.session import create_engine_and_session_factory, initialize_database
from app.services.refresh import RefreshService

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""

    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    engine, session_factory = create_engine_and_session_factory(resolved_settings.database_url)
    templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))
    refresh_service = RefreshService(
        settings=resolved_settings,
        session_factory=session_factory,
        clients=[
            SampleFeedClient(
                resolved_settings.sample_data_path,
                enabled=resolved_settings.include_sample_data,
            ),
            OtxClient(resolved_settings),
        ],
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        initialize_database(engine)
        if resolved_settings.bootstrap_sample_data:
            refresh_service.bootstrap_if_empty()

        scheduler = None
        if resolved_settings.scheduler_enabled:
            try:
                from apscheduler.schedulers.background import BackgroundScheduler
            except ModuleNotFoundError:
                logger.warning(
                    "Scheduler requested but APScheduler is not installed; continuing without it"
                )
            else:
                scheduler = BackgroundScheduler(timezone="UTC")
                scheduler.add_job(
                    lambda: refresh_service.refresh(force=False),
                    trigger="interval",
                    minutes=resolved_settings.refresh_interval_minutes,
                    id="threat-dashboard-refresh",
                    replace_existing=True,
                )
                scheduler.start()
                logger.info("Background refresh scheduler started")

        yield

        if scheduler is not None:
            scheduler.shutdown(wait=False)
        engine.dispose()

    app = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.templates = templates
    app.state.refresh_service = refresh_service

    register_exception_handlers(app)
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")
    app.include_router(router)
    return app


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized JSON exception handlers."""

    @app.exception_handler(ThreatDashboardError)
    async def handle_dashboard_error(
        request: Request,
        error: ThreatDashboardError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=error.status_code,
            content={
                "message": error.message,
                "details": error.details,
                "path": request.url.path,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        error: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "message": "Request validation failed",
                "details": error.errors(),
                "path": request.url.path,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        error: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled application error", exc_info=error)
        return JSONResponse(
            status_code=500,
            content={
                "message": "Unexpected server error",
                "details": {},
                "path": request.url.path,
            },
        )


app = create_app()
