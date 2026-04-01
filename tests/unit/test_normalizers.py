"""Unit tests for source normalization helpers."""

from __future__ import annotations

from app.services.normalizers import normalize_otx_indicator, normalize_sample_record


def test_normalize_sample_record_maps_into_common_schema() -> None:
    record = normalize_sample_record(
        {
            "indicator_type": "ip",
            "value": "198.51.100.11",
            "severity": "high",
            "category": "phishing",
            "confidence": 87,
            "first_seen": "2026-03-25T10:00:00Z",
            "last_seen": "2026-03-26T12:00:00Z",
            "sightings_count": 3,
            "tags": ["Sample", "Credential-Abuse"],
        }
    )

    assert record.source == "sample"
    assert record.indicator_type == "ip"
    assert record.value == "198.51.100.11"
    assert record.severity == "high"
    assert record.category == "phishing"
    assert record.confidence == 87
    assert record.sightings_count == 3
    assert record.tags == ["credential-abuse", "sample"]


def test_normalize_otx_indicator_maps_supported_indicator_and_context() -> None:
    pulse = {
        "id": "pulse-123",
        "name": "Phishing infrastructure cluster",
        "description": "Credential phishing cluster tracked from email lures",
        "tags": ["phishing", "email"],
        "created": "2026-03-29T00:00:00Z",
        "modified": "2026-03-31T08:30:00Z",
        "references": ["https://otx.alienvault.com/pulse/pulse-123"],
    }
    indicator = {
        "type": "domain",
        "indicator": "secure-login.example",
        "created": "2026-03-29T02:00:00Z",
        "title": "Credential lure domain",
        "description": "Seen in a phishing wave",
    }

    normalized = normalize_otx_indicator(pulse, indicator)

    assert normalized is not None
    assert normalized.source == "otx"
    assert normalized.indicator_type == "domain"
    assert normalized.value == "secure-login.example"
    assert normalized.severity in {"medium", "high"}
    assert normalized.category == "phishing"
    assert normalized.reference_url == "https://otx.alienvault.com/pulse/pulse-123"
    assert "phishing" in normalized.tags


def test_normalize_otx_indicator_skips_unsupported_types() -> None:
    pulse = {
        "name": "Generic pulse",
        "created": "2026-03-29T00:00:00Z",
        "modified": "2026-03-29T01:00:00Z",
    }
    indicator = {
        "type": "url",
        "indicator": "https://example.com/malicious",
        "created": "2026-03-29T00:00:00Z",
    }

    assert normalize_otx_indicator(pulse, indicator) is None
