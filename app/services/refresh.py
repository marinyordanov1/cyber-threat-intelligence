"""Refresh orchestration for sample and live threat-intelligence sources."""

from __future__ import annotations

from datetime import UTC, datetime
import logging
from typing import Iterable

from sqlalchemy.orm import Session, sessionmaker

from app.clients.base import ThreatFeedClient
from app.core.config import Settings
from app.core.exceptions import ThreatDashboardError
from app.schemas.indicator import RefreshResponse, RefreshSourceResult
from app.services.repository import ThreatRepository

logger = logging.getLogger(__name__)


def coerce_utc(value: datetime) -> datetime:
    """Normalize SQLite-returned datetimes into timezone-aware UTC values."""

    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


class RefreshService:
    """Refresh threat-intelligence sources, respecting cache TTLs and failures."""

    def __init__(
        self,
        *,
        settings: Settings,
        session_factory: sessionmaker[Session],
        clients: Iterable[ThreatFeedClient],
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.clients = {client.source_name: client for client in clients}

    @property
    def available_sources(self) -> list[str]:
        """Return the full list of known sources."""

        return list(self.clients.keys())

    @property
    def enabled_sources(self) -> list[str]:
        """Return sources that are currently enabled."""

        return [name for name, client in self.clients.items() if client.is_enabled()]

    def refresh(
        self,
        *,
        force: bool = False,
        sources: list[str] | None = None,
    ) -> RefreshResponse:
        """Refresh enabled sources and return per-source execution results."""

        selected_sources = sources or self.available_sources
        results: list[RefreshSourceResult] = []

        for source_name in selected_sources:
            client = self.clients.get(source_name)
            if client is None:
                results.append(
                    RefreshSourceResult(
                        source=source_name,
                        status="skipped",
                        message="Unknown source requested",
                    )
                )
                continue

            if not client.is_enabled():
                results.append(
                    RefreshSourceResult(
                        source=source_name,
                        status="skipped",
                        message="Source is disabled or missing credentials",
                    )
                )
                continue

            results.append(self._refresh_source(client, force=force))

        return RefreshResponse(results=results)

    def bootstrap_if_empty(self) -> None:
        """Seed the database with sample data on first run."""

        with self.session_factory() as session:
            repository = ThreatRepository(session)
            is_empty = repository.count_indicators() == 0

        if is_empty and "sample" in self.enabled_sources:
            logger.info("Bootstrapping local sample data into the dashboard database")
            self.refresh(force=True, sources=["sample"])

    def _refresh_source(
        self,
        client: ThreatFeedClient,
        *,
        force: bool,
    ) -> RefreshSourceResult:
        """Refresh a single source and record ingestion run metadata."""

        started_at = datetime.now(UTC)

        with self.session_factory() as session:
            repository = ThreatRepository(session)
            latest_success = repository.get_latest_successful_run(client.source_name)
            is_fresh = (
                latest_success is not None
                and (started_at - coerce_utc(latest_success.completed_at)) < self.settings.cache_ttl
            )

            if is_fresh and not force:
                completed_at = datetime.now(UTC)
                repository.record_ingestion_run(
                    source=client.source_name,
                    status="cached",
                    items_received=0,
                    items_saved=0,
                    cache_hit=True,
                    error_message=None,
                    started_at=started_at,
                    completed_at=completed_at,
                )
                session.commit()
                return RefreshSourceResult(
                    source=client.source_name,
                    status="cached",
                    message="Using cached indicators within TTL window",
                    items_received=0,
                    items_saved=0,
                    cache_hit=True,
                    completed_at=completed_at,
                )

            try:
                fetch_result = client.fetch()
                saved_count = repository.upsert_indicators(fetch_result.records)
                completed_at = datetime.now(UTC)
                repository.record_ingestion_run(
                    source=client.source_name,
                    status="success",
                    items_received=fetch_result.raw_items_received,
                    items_saved=saved_count,
                    cache_hit=False,
                    error_message=None,
                    started_at=started_at,
                    completed_at=completed_at,
                )
                session.commit()
                return RefreshSourceResult(
                    source=client.source_name,
                    status="success",
                    message="Refresh completed successfully",
                    items_received=fetch_result.raw_items_received,
                    items_saved=saved_count,
                    cache_hit=False,
                    completed_at=completed_at,
                )
            except ThreatDashboardError as error:
                session.rollback()
                completed_at = datetime.now(UTC)
                repository.record_ingestion_run(
                    source=client.source_name,
                    status="failed",
                    items_received=0,
                    items_saved=0,
                    cache_hit=False,
                    error_message=error.message,
                    started_at=started_at,
                    completed_at=completed_at,
                )
                session.commit()
                logger.warning("Source refresh failed: %s", error.message)
                return RefreshSourceResult(
                    source=client.source_name,
                    status="failed",
                    message=error.message,
                    completed_at=completed_at,
                )
            except Exception as error:  # pragma: no cover - last-resort safety net
                session.rollback()
                completed_at = datetime.now(UTC)
                repository.record_ingestion_run(
                    source=client.source_name,
                    status="failed",
                    items_received=0,
                    items_saved=0,
                    cache_hit=False,
                    error_message="Unexpected refresh failure",
                    started_at=started_at,
                    completed_at=completed_at,
                )
                session.commit()
                logger.exception("Unexpected refresh failure for source %s", client.source_name)
                return RefreshSourceResult(
                    source=client.source_name,
                    status="failed",
                    message=str(error),
                    completed_at=completed_at,
                )
