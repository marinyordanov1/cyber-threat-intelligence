"""Sample feed client that keeps the app runnable without API keys."""

from __future__ import annotations

import json
from pathlib import Path

from app.clients.base import FeedFetchResult
from app.core.exceptions import ConfigurationError, DataNormalizationError
from app.services.normalizers import normalize_sample_record


class SampleFeedClient:
    """Load curated, safe sample indicators from a local JSON file."""

    source_name = "sample"

    def __init__(self, sample_path: Path, *, enabled: bool = True) -> None:
        self.sample_path = sample_path
        self.enabled = enabled

    def is_enabled(self) -> bool:
        """The sample source is always available when configured."""

        return self.enabled

    def fetch(self) -> FeedFetchResult:
        """Load and normalize sample records."""

        if not self.sample_path.exists():
            raise ConfigurationError(f"Sample data file not found: {self.sample_path}")

        payload = json.loads(self.sample_path.read_text(encoding="utf-8"))
        if not isinstance(payload, list):
            raise ConfigurationError("Sample data must be a JSON array of indicator objects")

        records = []
        for record in payload:
            if not isinstance(record, dict):
                raise DataNormalizationError("Each sample data entry must be an object")
            records.append(normalize_sample_record(record))

        return FeedFetchResult(
            source=self.source_name,
            records=records,
            raw_items_received=len(payload),
        )
