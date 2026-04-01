"""Tests for upstream error handling and stale-data preservation."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import func, select

from app.clients.base import FeedFetchResult
from app.clients.otx import OtxClient
from app.core.config import Settings
from app.core.exceptions import UpstreamServiceError
from app.db.models import Indicator, IngestionRun
from app.schemas.indicator import IndicatorRecord
from app.services.refresh import RefreshService


def test_otx_client_raises_rate_limit_error_on_429() -> None:
    settings = Settings(otx_api_key="dummy-key", include_sample_data=False)
    client = OtxClient(settings)
    response = httpx.Response(
        429,
        headers={"Retry-After": "60"},
        request=httpx.Request("GET", "https://otx.alienvault.com/api/v1/pulses/subscribed"),
    )

    with patch.object(httpx.Client, "get", return_value=response):
        with pytest.raises(UpstreamServiceError) as error:
            client.fetch()

    assert error.value.status_code == 429
    assert error.value.details["source"] == "otx"


def test_otx_client_raises_upstream_error_on_server_failure() -> None:
    settings = Settings(otx_api_key="dummy-key", include_sample_data=False)
    client = OtxClient(settings)
    response = httpx.Response(
        503,
        request=httpx.Request("GET", "https://otx.alienvault.com/api/v1/pulses/subscribed"),
    )

    with patch.object(httpx.Client, "get", return_value=response):
        with pytest.raises(UpstreamServiceError) as error:
            client.fetch()

    assert error.value.status_code == 502
    assert error.value.details["upstream_status"] == 503


class TimeoutThenSuccessClient:
    """Fake client that can switch between success and timeout failures."""

    source_name = "sample"

    def __init__(self) -> None:
        self.raise_timeout = False

    def is_enabled(self) -> bool:
        return True

    def fetch(self) -> FeedFetchResult:
        if self.raise_timeout:
            raise httpx.ReadTimeout("timeout while reading passive feed response")

        return FeedFetchResult(
            source=self.source_name,
            records=[
                IndicatorRecord(
                    source="sample",
                    indicator_type="domain",
                    value="secure-login.example",
                    severity="high",
                    category="phishing",
                    confidence=82,
                    first_seen=datetime(2026, 3, 28, 9, 0, tzinfo=UTC),
                    last_seen=datetime(2026, 3, 31, 9, 0, tzinfo=UTC),
                    sightings_count=2,
                    tags=["sample"],
                    reference_url="https://example.com/report",
                    raw_payload={"value": "secure-login.example"},
                )
            ],
            raw_items_received=1,
        )


def test_refresh_failure_preserves_last_good_data(
    session_factory,
    temp_settings: Settings,
) -> None:
    client = TimeoutThenSuccessClient()
    service = RefreshService(
        settings=temp_settings,
        session_factory=session_factory,
        clients=[client],
    )

    success_response = service.refresh(force=True, sources=["sample"])
    client.raise_timeout = True
    failure_response = service.refresh(force=True, sources=["sample"])

    with session_factory() as session:
        indicator_count = session.scalar(select(func.count(Indicator.id)))
        latest_run = session.scalar(
            select(IngestionRun).order_by(IngestionRun.completed_at.desc()).limit(1)
        )

    assert success_response.results[0].status == "success"
    assert failure_response.results[0].status == "failed"
    assert indicator_count == 1
    assert latest_run is not None
    assert latest_run.status == "failed"
