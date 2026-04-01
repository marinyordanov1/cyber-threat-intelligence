"""Normalization helpers that convert source-specific records into a common schema."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from typing import Any

from app.core.exceptions import DataNormalizationError
from app.schemas.indicator import IndicatorRecord, SeverityLevel

logger = logging.getLogger(__name__)

OTX_INDICATOR_TYPE_MAP = {
    "ipv4": "ip",
    "ipv6": "ip",
    "cidr": "ip",
    "domain": "domain",
    "hostname": "domain",
    "filehash-md5": "hash",
    "filehash-sha1": "hash",
    "filehash-sha256": "hash",
    "md5": "hash",
    "sha1": "hash",
    "sha256": "hash",
}

CATEGORY_KEYWORDS = {
    "ransomware": "ransomware",
    "phishing": "phishing",
    "botnet": "botnet",
    "c2": "command-and-control",
    "command and control": "command-and-control",
    "malware": "malware",
    "scanner": "reconnaissance",
    "bruteforce": "credential-abuse",
    "credential": "credential-abuse",
}

SEVERITY_KEYWORDS: dict[SeverityLevel, tuple[str, ...]] = {
    "critical": ("ransomware", "wiper", "critical"),
    "high": ("apt", "botnet", "c2", "command and control", "exploit"),
    "medium": ("phishing", "malware", "suspicious", "credential"),
    "low": (),
}


def utc_now() -> datetime:
    """Return the current UTC timestamp."""

    return datetime.now(UTC)


def parse_datetime(value: Any) -> datetime:
    """Parse source timestamps into timezone-aware UTC datetimes."""

    if value is None or value == "":
        return utc_now()

    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)

    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise DataNormalizationError(f"Unsupported datetime value: {value}") from error

    return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def infer_indicator_type(raw_type: str | None) -> str | None:
    """Map source-specific indicator types into the supported dashboard types."""

    if not raw_type:
        return None
    return OTX_INDICATOR_TYPE_MAP.get(raw_type.strip().lower())


def infer_severity(*parts: str) -> SeverityLevel:
    """Heuristically derive a severity level from textual context."""

    context = " ".join(part for part in parts if part).lower()
    for severity, keywords in SEVERITY_KEYWORDS.items():
        if any(keyword in context for keyword in keywords):
            return severity
    return "medium"


def infer_category(*parts: str) -> str:
    """Derive a human-readable category from tags or descriptions."""

    context = " ".join(part for part in parts if part).lower()
    for keyword, category in CATEGORY_KEYWORDS.items():
        if keyword in context:
            return category
    return "threat-intelligence"


def normalize_sample_record(record: dict[str, Any]) -> IndicatorRecord:
    """Normalize a bundled sample indicator into the common schema."""

    try:
        indicator_type = record["indicator_type"].strip().lower()
        value = record["value"]
    except KeyError as error:
        raise DataNormalizationError("Sample record is missing a required field") from error

    return IndicatorRecord(
        source="sample",
        indicator_type=indicator_type,  # type: ignore[arg-type]
        value=value,
        severity=record.get("severity", "medium"),
        category=record.get("category", "threat-intelligence"),
        confidence=int(record.get("confidence", 50)),
        first_seen=parse_datetime(record.get("first_seen")),
        last_seen=parse_datetime(record.get("last_seen")),
        sightings_count=int(record.get("sightings_count", 1)),
        tags=list(record.get("tags", [])),
        reference_url=record.get("reference_url"),
        raw_payload=record,
        ingested_at=parse_datetime(record.get("ingested_at") or utc_now()),
    )


def normalize_otx_indicator(
    pulse: dict[str, Any],
    indicator: dict[str, Any],
) -> IndicatorRecord | None:
    """Normalize a single OTX pulse indicator into the common schema."""

    indicator_type = infer_indicator_type(indicator.get("type"))
    if indicator_type is None:
        return None

    value = indicator.get("indicator")
    if not value:
        raise DataNormalizationError("OTX indicator is missing its value")

    pulse_name = str(pulse.get("name", ""))
    pulse_description = str(pulse.get("description", ""))
    indicator_title = str(indicator.get("title", ""))
    indicator_description = str(indicator.get("description", ""))

    pulse_tags = [str(tag) for tag in pulse.get("tags", []) if tag]
    pulse_references = pulse.get("references", [])
    reference_url = None
    if isinstance(pulse_references, list) and pulse_references:
        reference_url = str(pulse_references[0])
    elif pulse.get("id"):
        reference_url = f"https://otx.alienvault.com/pulse/{pulse['id']}"

    severity = infer_severity(
        pulse_name,
        pulse_description,
        indicator_title,
        indicator_description,
        " ".join(pulse_tags),
    )
    confidence = 85 if severity in {"high", "critical"} else 70
    category = infer_category(
        pulse_name,
        pulse_description,
        indicator_title,
        indicator_description,
        " ".join(pulse_tags),
    )

    first_seen = parse_datetime(indicator.get("created") or pulse.get("created"))
    last_seen = parse_datetime(pulse.get("modified") or indicator.get("created"))

    raw_payload = {
        "pulse": {
            "id": pulse.get("id"),
            "name": pulse_name,
            "description": pulse_description,
            "tags": pulse_tags,
            "created": pulse.get("created"),
            "modified": pulse.get("modified"),
        },
        "indicator": indicator,
    }

    return IndicatorRecord(
        source="otx",
        indicator_type=indicator_type,  # type: ignore[arg-type]
        value=str(value),
        severity=severity,
        category=category,
        confidence=confidence,
        first_seen=first_seen,
        last_seen=last_seen,
        sightings_count=1,
        tags=pulse_tags + [str(indicator.get("type", ""))],
        reference_url=reference_url,
        raw_payload=raw_payload,
        ingested_at=utc_now(),
    )
