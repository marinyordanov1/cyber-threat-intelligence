"""Protocols and shared models for feed clients."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.schemas.indicator import IndicatorRecord


@dataclass(slots=True)
class FeedFetchResult:
    """Normalized fetch result returned by a threat-intel client."""

    source: str
    records: list[IndicatorRecord]
    raw_items_received: int
    metadata: dict[str, Any] = field(default_factory=dict)


class ThreatFeedClient(Protocol):
    """Protocol implemented by every passive feed connector."""

    source_name: str

    def is_enabled(self) -> bool:
        """Return whether this client should participate in refreshes."""

    def fetch(self) -> FeedFetchResult:
        """Fetch and normalize records for this source."""
