"""Integration tests for the FastAPI routes."""

from __future__ import annotations


def test_dashboard_route_renders_warning_and_summary(client) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Defensive Threat Dashboard" in response.text
    assert "strictly defensive" in response.text


def test_health_endpoint_reports_ok(client) -> None:
    response = client.get("/health")
    payload = response.json()

    assert response.status_code == 200
    assert payload["status"] == "ok"
    assert "sample" in payload["enabled_sources"]


def test_summary_endpoint_returns_bootstrapped_metrics(client) -> None:
    response = client.get("/api/v1/summary")
    payload = response.json()

    assert response.status_code == 200
    assert payload["total_indicators"] >= 1
    assert payload["indicators_by_type"]["ip"] >= 1


def test_summary_endpoint_supports_filters(client) -> None:
    response = client.get(
        "/api/v1/summary",
        params={"source": "sample", "indicator_type": "domain", "severity": "high"},
    )
    payload = response.json()

    assert response.status_code == 200
    assert payload["total_indicators"] == 1
    assert payload["total_sources"] == 1
    assert payload["indicators_by_type"] == {"domain": 1}
    assert payload["severity_breakdown"] == {"high": 1}
    assert all(item["source"] == "sample" for item in payload["top_indicators"])


def test_indicators_endpoint_supports_filters(client) -> None:
    response = client.get(
        "/api/v1/indicators",
        params={"indicator_type": "ip", "severity": "critical", "limit": 10},
    )
    payload = response.json()

    assert response.status_code == 200
    assert payload["count"] >= 1
    assert all(item["indicator_type"] == "ip" for item in payload["items"])
    assert all(item["severity"] == "critical" for item in payload["items"])


def test_refresh_endpoint_runs_successfully(client) -> None:
    response = client.post("/api/v1/refresh", params={"force": "true"})
    payload = response.json()

    assert response.status_code == 200
    statuses = {entry["source"]: entry["status"] for entry in payload["results"]}
    assert statuses["sample"] in {"success", "cached"}
