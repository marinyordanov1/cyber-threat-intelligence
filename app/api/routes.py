"""HTTP routes for the dashboard UI and REST API."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.indicator import IndicatorListResponse, RefreshResponse, SummaryResponse, TrendPoint
from app.services.metrics import MetricsService
from app.services.refresh import RefreshService

router = APIRouter()


def get_settings_dependency(request: Request) -> Settings:
    """Return app settings from application state."""

    return request.app.state.settings


def get_session(request: Request):
    """Yield a request-scoped database session."""

    session_factory = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_refresh_service(request: Request) -> RefreshService:
    """Return the configured refresh service."""

    return request.app.state.refresh_service


def build_dashboard_context(
    *,
    request: Request,
    session: Session,
    settings: Settings,
    refresh_service: RefreshService,
    source: str | None,
    indicator_type: str | None,
    severity: str | None,
    query: str | None,
    limit: int,
) -> dict[str, Any]:
    """Build the server-rendered dashboard context."""

    metrics = MetricsService(session, settings)
    is_filtered = any([source, indicator_type, severity, query])
    summary = metrics.get_summary(
        available_sources=refresh_service.available_sources,
        enabled_sources=refresh_service.enabled_sources,
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
    )
    count, indicators = metrics.get_indicators(
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
        limit=limit,
    )
    trends = metrics.get_trends(
        days=7,
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
    )

    trend_totals: dict[str, int] = {}
    for point in trends:
        trend_totals[point.date] = trend_totals.get(point.date, 0) + point.items_saved

    return {
        "request": request,
        "settings": settings,
        "summary": summary.model_dump(),
        "indicators": indicators,
        "indicator_count": count,
        "trends": [point.model_dump() for point in trends],
        "trend_totals": trend_totals,
        "is_filtered": is_filtered,
        "summary_scope": "matching current filters" if is_filtered else "across all cached indicators",
        "filters": {
            "source": source or "",
            "indicator_type": indicator_type or "",
            "severity": severity or "",
            "query": query or "",
            "limit": limit,
        },
        "source_options": refresh_service.available_sources,
        "indicator_type_options": ["ip", "domain", "hash"],
        "severity_options": ["low", "medium", "high", "critical"],
    }


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    source: str | None = Query(default=None),
    indicator_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    query: str | None = Query(default=None, min_length=0, max_length=200),
    limit: int | None = Query(default=None, ge=5, le=100),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_dependency),
    refresh_service: RefreshService = Depends(get_refresh_service),
) -> HTMLResponse:
    """Render the primary dashboard page."""

    templates = request.app.state.templates
    resolved_limit = limit or settings.default_indicator_limit
    context = build_dashboard_context(
        request=request,
        session=session,
        settings=settings,
        refresh_service=refresh_service,
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
        limit=resolved_limit,
    )
    return templates.TemplateResponse(request, "dashboard.html", context)


@router.get("/health")
def health(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_dependency),
    refresh_service: RefreshService = Depends(get_refresh_service),
) -> dict[str, Any]:
    """Return a lightweight health payload."""

    session.execute(text("SELECT 1"))
    metrics = MetricsService(session, settings)
    summary = metrics.get_summary(
        available_sources=refresh_service.available_sources,
        enabled_sources=refresh_service.enabled_sources,
    )
    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "ok",
        "enabled_sources": refresh_service.enabled_sources,
        "stale_sources": summary.stale_sources,
    }


@router.get("/api/v1/summary", response_model=SummaryResponse)
def summary_api(
    source: str | None = Query(default=None),
    indicator_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    query: str | None = Query(default=None, min_length=0, max_length=200),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_dependency),
    refresh_service: RefreshService = Depends(get_refresh_service),
) -> SummaryResponse:
    """Return top-level dashboard summary metrics."""

    metrics = MetricsService(session, settings)
    return metrics.get_summary(
        available_sources=refresh_service.available_sources,
        enabled_sources=refresh_service.enabled_sources,
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
    )


@router.get("/api/v1/indicators", response_model=IndicatorListResponse)
def indicators_api(
    source: str | None = Query(default=None),
    indicator_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    query: str | None = Query(default=None, min_length=0, max_length=200),
    limit: int | None = Query(default=None, ge=5, le=100),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_dependency),
) -> IndicatorListResponse:
    """Return filtered indicators from the local cache."""

    metrics = MetricsService(session, settings)
    count, items = metrics.get_indicators(
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
        limit=limit,
    )
    return IndicatorListResponse(count=count, items=items)


@router.get("/api/v1/trends", response_model=list[TrendPoint])
def trends_api(
    days: int = Query(default=7, ge=1, le=30),
    source: str | None = Query(default=None),
    indicator_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    query: str | None = Query(default=None, min_length=0, max_length=200),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings_dependency),
) -> list[TrendPoint]:
    """Return feed activity trends."""

    metrics = MetricsService(session, settings)
    return metrics.get_trends(
        days=days,
        source=source,
        indicator_type=indicator_type,
        severity=severity,
        query=query,
    )


@router.post("/api/v1/refresh", response_model=RefreshResponse)
def refresh_api(
    force: bool = Query(default=False),
    source: str | None = Query(default=None),
    refresh_service: RefreshService = Depends(get_refresh_service),
) -> RefreshResponse:
    """Refresh one source or every configured source."""

    requested_sources = [source] if source else None
    return refresh_service.refresh(force=force, sources=requested_sources)
