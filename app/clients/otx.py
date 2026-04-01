"""AlienVault OTX passive client for subscribed pulse indicators."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.clients.base import FeedFetchResult
from app.core.config import Settings
from app.core.exceptions import ConfigurationError, DataNormalizationError, UpstreamServiceError
from app.services.normalizers import normalize_otx_indicator

logger = logging.getLogger(__name__)


class OtxClient:
    """Read-only AlienVault OTX client for subscribed pulse metadata."""

    source_name = "otx"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def is_enabled(self) -> bool:
        """Return whether an OTX API key is configured."""

        return bool(
            self.settings.otx_api_key
            and self.settings.otx_api_key.get_secret_value().strip()
        )

    def fetch(self) -> FeedFetchResult:
        """Fetch one or more pages of subscribed OTX pulses and normalize indicators."""

        if not self.is_enabled():
            raise ConfigurationError("OTX API key is not configured")

        headers = {
            "Accept": "application/json",
            "X-OTX-API-KEY": self.settings.otx_api_key.get_secret_value(),
        }

        normalized_records = []
        raw_items_received = 0

        with httpx.Client(
            base_url=self.settings.otx_base_url,
            headers=headers,
            timeout=self.settings.request_timeout_seconds,
            follow_redirects=True,
        ) as client:
            for page_number in range(1, self.settings.otx_max_pages + 1):
                response = client.get(
                    "/api/v1/pulses/subscribed",
                    params={
                        "limit": self.settings.otx_pulse_limit,
                        "page": page_number,
                    },
                )
                self._raise_for_status(response)
                payload = response.json()
                pulses = self._extract_pulses(payload)

                if not pulses:
                    break

                for pulse in pulses:
                    indicators = pulse.get("indicators", [])
                    if not isinstance(indicators, list):
                        continue

                    raw_items_received += len(indicators)
                    for indicator in indicators:
                        try:
                            normalized = normalize_otx_indicator(pulse, indicator)
                        except DataNormalizationError:
                            logger.warning(
                                "Skipping malformed OTX indicator",
                                extra={"pulse_id": pulse.get("id")},
                                exc_info=True,
                            )
                            continue

                        if normalized is not None:
                            normalized_records.append(normalized)

                if len(pulses) < self.settings.otx_pulse_limit:
                    break

        return FeedFetchResult(
            source=self.source_name,
            records=normalized_records,
            raw_items_received=raw_items_received,
        )

    def _extract_pulses(self, payload: dict[str, Any] | list[Any]) -> list[dict[str, Any]]:
        """Normalize the OTX pulse list container shape."""

        if isinstance(payload, list):
            return [pulse for pulse in payload if isinstance(pulse, dict)]

        if isinstance(payload, dict):
            results = payload.get("results", [])
            if isinstance(results, list):
                return [pulse for pulse in results if isinstance(pulse, dict)]

        raise UpstreamServiceError(
            "Unexpected OTX response format",
            source=self.source_name,
            status_code=502,
        )

    def _raise_for_status(self, response: httpx.Response) -> None:
        """Raise a normalized upstream error for non-success responses."""

        if response.status_code < 400:
            return

        if response.status_code == 429:
            raise UpstreamServiceError(
                "OTX rate limit reached",
                source=self.source_name,
                status_code=429,
                details={"retry_after": response.headers.get("Retry-After")},
            )

        if response.status_code >= 500:
            raise UpstreamServiceError(
                "OTX returned a server-side error",
                source=self.source_name,
                status_code=502,
                details={"upstream_status": response.status_code},
            )

        raise UpstreamServiceError(
            "OTX request failed",
            source=self.source_name,
            status_code=502,
            details={"upstream_status": response.status_code},
        )
