"""Read-model helpers for dashboard views and API summaries."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, desc, distinct, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Indicator, IngestionRun
from app.schemas.indicator import SourceHealth, SummaryResponse, TrendPoint
from app.services.repository import ThreatRepository


def coerce_utc(value: datetime | None) -> datetime | None:
    """Normalize SQLite-returned datetimes into timezone-aware UTC values."""

    if value is None:
        return None
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class MetricsService:
    """Query and serialize dashboard metrics from the local cache."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repository = ThreatRepository(session)

    def get_summary(
        self,
        *,
        available_sources: list[str],
        enabled_sources: list[str],
        source: str | None = None,
        indicator_type: str | None = None,
        severity: str | None = None,
        query: str | None = None,
    ) -> SummaryResponse:
        """Return the dashboard summary payload."""

        filtered_statement = self._build_indicator_statement(
            source=source,
            indicator_type=indicator_type,
            severity=severity,
            query=query,
        )
        filtered_subquery = filtered_statement.subquery()

        total_indicators = int(
            self.session.scalar(select(func.count()).select_from(filtered_subquery)) or 0
        )
        total_sources = int(
            self.session.scalar(select(func.count(distinct(filtered_subquery.c.source)))) or 0
        )
        indicators_by_type = self._aggregate_counts(
            filtered_subquery,
            "indicator_type",
        )
        severity_breakdown = self._aggregate_counts(
            filtered_subquery,
            "severity",
        )
        category_breakdown = self._aggregate_top_categories(
            filtered_subquery,
            limit=6,
        )
        top_indicators = self._top_indicators(
            filtered_statement,
            limit=10,
        )
        source_health = self.get_source_health(
            available_sources=available_sources,
            enabled_sources=enabled_sources,
        )
        latest_refresh = coerce_utc(
            self.session.scalar(select(func.max(IngestionRun.completed_at)))
        )
        stale_sources = [entry.source for entry in source_health if entry.stale]

        return SummaryResponse(
            total_indicators=total_indicators,
            total_sources=total_sources,
            indicators_by_type=indicators_by_type,
            severity_breakdown=severity_breakdown,
            category_breakdown=category_breakdown,
            top_indicators=top_indicators,
            source_health=source_health,
            stale_sources=stale_sources,
            last_refresh=latest_refresh,
        )

    def get_source_health(
        self,
        *,
        available_sources: list[str],
        enabled_sources: list[str],
    ) -> list[SourceHealth]:
        """Return freshness and health information for all known sources."""

        latest_runs = self._latest_runs()
        latest_successful_runs = self._latest_successful_runs()
        now = datetime.now(UTC)
        enabled_set = set(enabled_sources)

        health_entries: list[SourceHealth] = []
        for source in available_sources:
            enabled = source in enabled_set
            latest_run = latest_runs.get(source)
            latest_success = latest_successful_runs.get(source)

            if not enabled:
                health_entries.append(
                    SourceHealth(
                        source=source,
                        enabled=False,
                        status="disabled",
                        stale=False,
                    )
                )
                continue

            if latest_run is None:
                health_entries.append(
                    SourceHealth(
                        source=source,
                        enabled=True,
                        status="not_synced",
                        stale=True,
                    )
                )
                continue

            stale = latest_run.status == "failed"
            if latest_success is None:
                stale = True
            elif now - coerce_utc(latest_success.completed_at) > self.settings.cache_ttl:
                stale = True

            health_entries.append(
                SourceHealth(
                    source=source,
                    enabled=True,
                    status="stale" if stale and latest_run.status != "failed" else latest_run.status,
                    stale=stale,
                    last_completed_at=coerce_utc(latest_run.completed_at),
                    error_message=latest_run.error_message,
                    cache_hit=latest_run.cache_hit,
                )
            )

        return health_entries

    def get_indicators(
        self,
        *,
        source: str | None = None,
        indicator_type: str | None = None,
        severity: str | None = None,
        query: str | None = None,
        limit: int | None = None,
    ) -> tuple[int, list[dict[str, Any]]]:
        """Return filtered indicators for the API and dashboard table."""

        statement = self._build_indicator_statement(
            source=source,
            indicator_type=indicator_type,
            severity=severity,
            query=query,
        )

        count = int(
            self.session.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        applied_limit = limit or self.settings.default_indicator_limit
        rows = self.session.scalars(
            statement.order_by(desc(Indicator.last_seen), desc(Indicator.confidence)).limit(
                applied_limit
            )
        ).all()

        return count, [self._serialize_indicator(row) for row in rows]

    def get_trends(
        self,
        *,
        days: int = 7,
        source: str | None = None,
        indicator_type: str | None = None,
        severity: str | None = None,
        query: str | None = None,
    ) -> list[TrendPoint]:
        """Return recent indicator activity by day and source."""

        since = datetime.now(UTC) - timedelta(days=days - 1)
        filtered_statement = self._build_indicator_statement(
            source=source,
            indicator_type=indicator_type,
            severity=severity,
            query=query,
        ).where(Indicator.last_seen >= since)
        filtered_subquery = filtered_statement.subquery()

        statement = (
            select(
                func.date(filtered_subquery.c.last_seen).label("day"),
                filtered_subquery.c.source.label("source"),
                func.count().label("items_saved"),
            )
            .select_from(filtered_subquery)
            .group_by(func.date(filtered_subquery.c.last_seen), filtered_subquery.c.source)
            .order_by("day", filtered_subquery.c.source)
        )

        return [
            TrendPoint(date=row.day, source=row.source, items_saved=row.items_saved or 0)
            for row in self.session.execute(statement)
        ]

    def _build_indicator_statement(
        self,
        *,
        source: str | None = None,
        indicator_type: str | None = None,
        severity: str | None = None,
        query: str | None = None,
    ) -> Select[tuple[Indicator]]:
        """Build a reusable filtered indicator statement."""

        statement = select(Indicator)

        if source:
            statement = statement.where(Indicator.source == source)
        if indicator_type:
            statement = statement.where(Indicator.indicator_type == indicator_type)
        if severity:
            statement = statement.where(Indicator.severity == severity)
        if query:
            search_term = f"%{query.strip().lower()}%"
            statement = statement.where(
                or_(
                    func.lower(Indicator.value).like(search_term),
                    func.lower(Indicator.category).like(search_term),
                )
            )

        return statement

    def _aggregate_counts(self, subquery: Any, column_name: str) -> dict[str, int]:
        """Aggregate counts for a given grouped column."""

        column = getattr(subquery.c, column_name)
        statement = select(column, func.count()).select_from(subquery).group_by(column)
        counts = defaultdict(int)
        for value, count in self.session.execute(statement):
            counts[str(value)] = int(count)
        return dict(counts)

    def _aggregate_top_categories(self, subquery: Any, *, limit: int) -> list[dict[str, Any]]:
        """Return the top indicator categories by count."""

        statement = (
            select(subquery.c.category, func.count().label("count"))
            .select_from(subquery)
            .group_by(subquery.c.category)
            .order_by(desc("count"), subquery.c.category)
            .limit(limit)
        )
        return [
            {"category": category, "count": int(count)}
            for category, count in self.session.execute(statement)
        ]

    def _top_indicators(self, statement: Select[tuple[Indicator]], *, limit: int) -> list[dict[str, Any]]:
        """Return the most frequently observed indicators."""

        ordered_statement = (
            statement
            .order_by(desc(Indicator.sightings_count), desc(Indicator.confidence))
            .limit(limit)
        )
        return [
            self._serialize_indicator(indicator)
            for indicator in self.session.scalars(ordered_statement)
        ]

    def _latest_runs(self) -> dict[str, IngestionRun]:
        """Return the latest run per source."""

        statement = select(IngestionRun).order_by(desc(IngestionRun.completed_at))
        latest_runs: dict[str, IngestionRun] = {}
        for run in self.session.scalars(statement):
            latest_runs.setdefault(run.source, run)
        return latest_runs

    def _latest_successful_runs(self) -> dict[str, IngestionRun]:
        """Return the latest successful or cached run per source."""

        statement = (
            select(IngestionRun)
            .where(IngestionRun.status.in_(("success", "cached")))
            .order_by(desc(IngestionRun.completed_at))
        )
        latest_runs: dict[str, IngestionRun] = {}
        for run in self.session.scalars(statement):
            latest_runs.setdefault(run.source, run)
        return latest_runs

    def _serialize_indicator(self, indicator: Indicator) -> dict[str, Any]:
        """Convert an indicator model into a JSON-safe dictionary."""

        return {
            "id": indicator.id,
            "source": indicator.source,
            "indicator_type": indicator.indicator_type,
            "value": indicator.value,
            "severity": indicator.severity,
            "category": indicator.category,
            "confidence": indicator.confidence,
            "first_seen": coerce_utc(indicator.first_seen),
            "last_seen": coerce_utc(indicator.last_seen),
            "sightings_count": indicator.sightings_count,
            "tags": indicator.tags or [],
            "reference_url": indicator.reference_url,
            "ingested_at": coerce_utc(indicator.ingested_at),
        }
