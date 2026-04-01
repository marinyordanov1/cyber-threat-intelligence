"""Repository helpers for persistence and deduplicated upserts."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models import Indicator, IngestionRun
from app.schemas.indicator import IndicatorRecord, SEVERITY_PRIORITY


def coerce_utc(value: datetime) -> datetime:
    """Normalize SQLite-returned datetimes into timezone-aware UTC values."""

    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class ThreatRepository:
    """Database access helpers used by refresh and reporting services."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def count_indicators(self) -> int:
        """Return the total number of stored indicators."""

        return int(self.session.scalar(select(func.count(Indicator.id))) or 0)

    def get_latest_run_for_source(self, source: str) -> IngestionRun | None:
        """Return the most recent ingestion run for a source."""

        statement = (
            select(IngestionRun)
            .where(IngestionRun.source == source)
            .order_by(desc(IngestionRun.completed_at))
            .limit(1)
        )
        return self.session.scalar(statement)

    def get_latest_successful_run(self, source: str) -> IngestionRun | None:
        """Return the latest successful or cached run for a source."""

        statement = (
            select(IngestionRun)
            .where(
                IngestionRun.source == source,
                IngestionRun.status.in_(("success", "cached")),
            )
            .order_by(desc(IngestionRun.completed_at))
            .limit(1)
        )
        return self.session.scalar(statement)

    def record_ingestion_run(
        self,
        *,
        source: str,
        status: str,
        items_received: int,
        items_saved: int,
        cache_hit: bool,
        error_message: str | None,
        started_at: datetime,
        completed_at: datetime,
    ) -> IngestionRun:
        """Persist an ingestion-run record."""

        ingestion_run = IngestionRun(
            source=source,
            status=status,
            items_received=items_received,
            items_saved=items_saved,
            cache_hit=cache_hit,
            error_message=error_message,
            started_at=started_at,
            completed_at=completed_at,
        )
        self.session.add(ingestion_run)
        self.session.flush()
        return ingestion_run

    def upsert_indicators(self, records: list[IndicatorRecord]) -> int:
        """Insert or update normalized indicators with source-level deduplication."""

        saved_count = 0
        tracked_indicators: dict[tuple[str, str, str], Indicator] = {}
        processed_batch_keys: set[tuple[str, str, str]] = set()

        for record in records:
            key = (record.source, record.indicator_type, record.value)
            existing = tracked_indicators.get(key)

            if existing is None:
                statement = select(Indicator).where(
                    Indicator.source == record.source,
                    Indicator.indicator_type == record.indicator_type,
                    Indicator.value == record.value,
                )
                existing = self.session.scalar(statement)

            if existing is None:
                existing = Indicator(
                    source=record.source,
                    indicator_type=record.indicator_type,
                    value=record.value,
                    severity=record.severity,
                    category=record.category,
                    confidence=record.confidence,
                    first_seen=record.first_seen,
                    last_seen=record.last_seen,
                    sightings_count=record.sightings_count,
                    tags=record.tags,
                    reference_url=record.reference_url,
                    raw_payload=record.raw_payload,
                    ingested_at=record.ingested_at,
                )
                self.session.add(existing)
                tracked_indicators[key] = existing
                processed_batch_keys.add(key)
                saved_count += 1
                continue

            tracked_indicators[key] = existing

            if SEVERITY_PRIORITY.get(record.severity, 0) > SEVERITY_PRIORITY.get(
                existing.severity, 0
            ):
                existing.severity = record.severity

            existing.category = record.category or existing.category
            existing.confidence = max(existing.confidence, record.confidence)
            existing.first_seen = min(
                coerce_utc(existing.first_seen),
                coerce_utc(record.first_seen),
            )
            existing.last_seen = max(
                coerce_utc(existing.last_seen),
                coerce_utc(record.last_seen),
            )
            if key in processed_batch_keys:
                existing.sightings_count += record.sightings_count
            else:
                existing.sightings_count = record.sightings_count
                processed_batch_keys.add(key)
            existing.tags = sorted(set((existing.tags or []) + record.tags))
            existing.reference_url = record.reference_url or existing.reference_url
            existing.raw_payload = record.raw_payload
            existing.ingested_at = max(
                coerce_utc(existing.ingested_at),
                coerce_utc(record.ingested_at),
            )
            saved_count += 1

        self.session.flush()
        return saved_count
