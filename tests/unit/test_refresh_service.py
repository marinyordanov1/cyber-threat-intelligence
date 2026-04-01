"""Unit tests for refresh orchestration and repository upserts."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from app.clients.base import FeedFetchResult
from app.core.config import Settings
from app.db.models import Indicator
from app.schemas.indicator import IndicatorRecord
from app.services.refresh import RefreshService


def make_indicator(
    *,
    source: str = "sample",
    value: str = "203.0.113.10",
    severity: str = "medium",
    sightings_count: int = 1,
    confidence: int = 50,
) -> IndicatorRecord:
    return IndicatorRecord(
        source=source,
        indicator_type="ip",
        value=value,
        severity=severity,  # type: ignore[arg-type]
        category="phishing",
        confidence=confidence,
        first_seen=datetime(2026, 3, 30, 10, 0, tzinfo=UTC),
        last_seen=datetime(2026, 3, 31, 12, 0, tzinfo=UTC),
        sightings_count=sightings_count,
        tags=["sample"],
        reference_url="https://example.com/report",
        raw_payload={"value": value},
    )


class FakeClient:
    """Simple fake client used for refresh service tests."""

    def __init__(self, records: list[IndicatorRecord]) -> None:
        self.source_name = "sample"
        self.records = records
        self.calls = 0
        self.enabled = True

    def is_enabled(self) -> bool:
        return self.enabled

    def fetch(self) -> FeedFetchResult:
        self.calls += 1
        return FeedFetchResult(
            source=self.source_name,
            records=self.records,
            raw_items_received=len(self.records),
        )


def test_refresh_uses_cache_within_ttl(
    session_factory,
    temp_settings: Settings,
) -> None:
    client = FakeClient([make_indicator()])
    service = RefreshService(
        settings=temp_settings,
        session_factory=session_factory,
        clients=[client],
    )

    first = service.refresh(force=False, sources=["sample"])
    second = service.refresh(force=False, sources=["sample"])

    assert first.results[0].status == "success"
    assert second.results[0].status == "cached"
    assert client.calls == 1


def test_refresh_upserts_duplicate_indicator_and_replaces_snapshot_sightings(
    session_factory,
    temp_settings: Settings,
) -> None:
    client = FakeClient([make_indicator(sightings_count=2, severity="medium", confidence=60)])
    service = RefreshService(
        settings=temp_settings,
        session_factory=session_factory,
        clients=[client],
    )
    service.refresh(force=True, sources=["sample"])

    client.records = [make_indicator(sightings_count=3, severity="critical", confidence=95)]
    service.refresh(force=True, sources=["sample"])

    with session_factory() as session:
        indicator = session.scalar(select(Indicator).where(Indicator.value == "203.0.113.10"))

    assert indicator is not None
    assert indicator.sightings_count == 3
    assert indicator.severity == "critical"
    assert indicator.confidence == 95


def test_refresh_merges_duplicate_records_inside_single_batch(
    session_factory,
    temp_settings: Settings,
) -> None:
    duplicate_value = "198.51.100.50"
    client = FakeClient(
        [
            make_indicator(
                value=duplicate_value,
                sightings_count=1,
                severity="medium",
                confidence=55,
            ),
            make_indicator(
                value=duplicate_value,
                sightings_count=4,
                severity="high",
                confidence=88,
            ),
        ]
    )
    service = RefreshService(
        settings=temp_settings,
        session_factory=session_factory,
        clients=[client],
    )

    response = service.refresh(force=True, sources=["sample"])

    with session_factory() as session:
        indicators = session.scalars(
            select(Indicator).where(Indicator.value == duplicate_value)
        ).all()

    assert response.results[0].status == "success"
    assert len(indicators) == 1
    assert indicators[0].sightings_count == 5
    assert indicators[0].severity == "high"
    assert indicators[0].confidence == 88
