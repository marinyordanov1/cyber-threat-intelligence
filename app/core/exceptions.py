"""Custom exception types for application and upstream errors."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class ThreatDashboardError(Exception):
    """Base application exception carrying an HTTP-style status code."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 500,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = dict(details or {})


class ConfigurationError(ThreatDashboardError):
    """Raised when required local configuration is missing or invalid."""

    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(message, status_code=500, **kwargs)


class DataNormalizationError(ThreatDashboardError):
    """Raised when a feed record cannot be normalized safely."""

    def __init__(self, message: str, **kwargs: Any) -> None:
        super().__init__(message, status_code=422, **kwargs)


class UpstreamServiceError(ThreatDashboardError):
    """Raised when an upstream feed API returns an error."""

    def __init__(
        self,
        message: str,
        *,
        source: str,
        status_code: int = 502,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        upstream_details = {"source": source}
        if details:
            upstream_details.update(details)
        super().__init__(message, status_code=status_code, details=upstream_details)
