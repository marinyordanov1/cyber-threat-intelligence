"""Pydantic schemas for normalized indicators and API responses."""

from __future__ import annotations

from datetime import UTC, datetime
import ipaddress
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

IndicatorType = Literal["ip", "domain", "hash"]
SeverityLevel = Literal["low", "medium", "high", "critical"]

SEVERITY_PRIORITY = {"low": 1, "medium": 2, "high": 3, "critical": 4}
HASH_LENGTHS = {32, 40, 64}
DOMAIN_PATTERN = re.compile(r"^(?=.{1,253}$)(?!-)[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")


class IndicatorRecord(BaseModel):
    """Normalized threat-intelligence record persisted by the dashboard."""

    source: str = Field(min_length=1, max_length=50)
    indicator_type: IndicatorType
    value: str = Field(min_length=1, max_length=512)
    severity: SeverityLevel = "medium"
    category: str = Field(default="threat-intelligence", min_length=1, max_length=128)
    confidence: int = Field(default=50, ge=0, le=100)
    first_seen: datetime
    last_seen: datetime
    sightings_count: int = Field(default=1, ge=1)
    tags: list[str] = Field(default_factory=list)
    reference_url: str | None = Field(default=None, max_length=512)
    raw_payload: dict[str, Any] = Field(default_factory=dict)
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def validate_record(self) -> "IndicatorRecord":
        """Validate indicator content according to its normalized type."""

        self.source = self.source.strip().lower()
        self.category = self.category.strip().lower()
        self.value = self.value.strip()
        self.tags = sorted({tag.strip().lower() for tag in self.tags if tag and tag.strip()})

        if self.first_seen.tzinfo is None:
            self.first_seen = self.first_seen.replace(tzinfo=UTC)
        if self.last_seen.tzinfo is None:
            self.last_seen = self.last_seen.replace(tzinfo=UTC)
        if self.ingested_at.tzinfo is None:
            self.ingested_at = self.ingested_at.replace(tzinfo=UTC)

        if self.last_seen < self.first_seen:
            raise ValueError("last_seen must be greater than or equal to first_seen")

        if self.indicator_type == "ip":
            try:
                if "/" in self.value:
                    ipaddress.ip_network(self.value, strict=False)
                else:
                    ipaddress.ip_address(self.value)
            except ValueError as error:
                raise ValueError(f"Invalid IP indicator: {self.value}") from error
        elif self.indicator_type == "domain":
            if not DOMAIN_PATTERN.fullmatch(self.value.lower()):
                raise ValueError(f"Invalid domain indicator: {self.value}")
        elif self.indicator_type == "hash":
            if len(self.value) not in HASH_LENGTHS or not re.fullmatch(
                r"[A-Fa-f0-9]+", self.value
            ):
                raise ValueError(f"Invalid hash indicator: {self.value}")

        return self


class SourceHealth(BaseModel):
    """Source freshness and ingestion status summary."""

    source: str
    enabled: bool
    status: str
    stale: bool
    last_completed_at: datetime | None = None
    error_message: str | None = None
    cache_hit: bool = False


class TrendPoint(BaseModel):
    """Aggregated activity trend point."""

    date: str
    source: str
    items_saved: int


class RefreshSourceResult(BaseModel):
    """Single-source refresh execution result."""

    source: str
    status: str
    message: str
    items_received: int = 0
    items_saved: int = 0
    cache_hit: bool = False
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RefreshResponse(BaseModel):
    """Refresh API response."""

    results: list[RefreshSourceResult]


class IndicatorListResponse(BaseModel):
    """Paginated indicator list response."""

    count: int
    items: list[dict[str, Any]]


class SummaryResponse(BaseModel):
    """Dashboard summary response."""

    total_indicators: int
    total_sources: int
    indicators_by_type: dict[str, int]
    severity_breakdown: dict[str, int]
    category_breakdown: list[dict[str, Any]]
    top_indicators: list[dict[str, Any]]
    source_health: list[SourceHealth]
    stale_sources: list[str]
    last_refresh: datetime | None = None
