# Architecture Notes

## Phase 1 Components
- `app/main.py`: FastAPI application factory, startup bootstrap, optional scheduler, and shared app state.
- `app/clients/`: passive connectors for bundled sample data and AlienVault OTX.
- `app/services/normalizers.py`: source-specific mapping into a unified indicator schema.
- `app/services/refresh.py`: TTL-aware refresh orchestration with stale-data preservation on failure.
- `app/services/metrics.py`: summary, trend, and filtered indicator queries for the API and dashboard.
- `app/db/`: SQLAlchemy models and session/bootstrap helpers.

## Data Flow
1. A source refresh is requested manually or by the optional scheduler.
2. The client fetches passive data from a local sample file or a configured live feed.
3. Source records are normalized into the shared `IndicatorRecord` schema.
4. SQLite upserts indicators and records the ingestion run status.
5. The dashboard and REST API read summary metrics from the cached local database.

## Safety Boundaries
- Only read-only public or authorized data sources are supported.
- No scanning, target enrichment, submission, or offensive operations are present.
- Failed upstream calls do not remove existing indicators; the UI surfaces stale status instead.
