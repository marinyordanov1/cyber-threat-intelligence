# Defensive Threat Dashboard

Defensive Threat Dashboard is a local-first cyber threat intelligence demo project that turns scattered feed data into a single, readable dashboard and REST API. The phase 1 MVP is intentionally scoped for legal, defensive, educational use only.

## Why This Project Exists
Threat analysts often have to pivot across multiple intel portals, inconsistent data shapes, and brittle free-tier APIs just to answer basic questions like:
- What new high-severity indicators appeared recently?
- Which feeds are active or stale?
- Are the most important indicators IPs, domains, or hashes?

This project solves that by providing a single defensive visibility layer for authorized public threat data.

## Defensive Scope Warning
- This project is strictly passive and defensive.
- It does not perform scanning, persistence, exploitation, payload delivery, credential collection, bypassing, or live target enrichment.
- Use only legitimate public or properly authorized APIs, and respect all provider terms, rate limits, and key restrictions.

## Project Overview
The dashboard aggregates threat indicators from multiple sources into a normalized SQLite cache, then presents recent indicators, severity summaries, category breakdowns, and feed activity trends through a FastAPI web app.

Phase 1 ships with:
- Bundled sample data so the app runs without credentials.
- An AlienVault OTX connector for read-only subscribed pulse ingestion when an API key is configured.
- A server-rendered dashboard and REST API.
- Tests covering normalization, caching, stale-data preservation, and core endpoints.

## Business Value
- Reduces context switching by combining scattered threat-intelligence sources into a single view.
- Gives analysts a quick triage surface for recent malicious IPs, domains, and hashes.
- Demonstrates production-style engineering concerns: normalization, caching, graceful degradation, configuration management, logging, and tests.
- Works well as a portfolio artifact because it is visual, practical, and safely scoped.

## Architecture
High-level flow:

`feed client -> normalizer -> refresh service -> SQLite -> metrics service -> dashboard/API`

Main components:
- `app/clients/`: passive source integrations.
- `app/services/normalizers.py`: source-to-schema mapping.
- `app/services/refresh.py`: manual/scheduled refresh with cache TTL handling.
- `app/services/metrics.py`: dashboard summaries, trends, and filtered reads.
- `app/db/models.py`: SQLite persistence for indicators and ingestion runs.
- `app/templates/` and `app/static/`: UI layer.

See `docs/architecture.md` for a concise component summary.

## Folder Structure
```text
app/
  api/
  clients/
  core/
  db/
  schemas/
  services/
  static/
  templates/
docs/
sample_data/
tests/
requirements.txt
.env.example
README.md
```

## Setup Instructions
1. Create and activate a virtual environment.
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and adjust values if needed.
   ```bash
   cp .env.example .env
   ```
4. Start the app:
   ```bash
   .venv/bin/uvicorn app.main:app --reload
   ```
5. Open `http://127.0.0.1:8000`.

### Quick Commands
```bash
make install
make run
make test
```

## Usage Examples
- Dashboard UI: `GET /`
- Health check: `GET /health`
- Summary API: `GET /api/v1/summary`
- Indicators API: `GET /api/v1/indicators?indicator_type=ip&severity=high`
- Trend API: `GET /api/v1/trends`
- Force a refresh: `POST /api/v1/refresh?force=true`

If `OTX_API_KEY` is not set, the application still runs using bundled sample data.

If `OTX_API_KEY` is set, you can trigger a live refresh with:
```bash
curl -X POST "http://127.0.0.1:8000/api/v1/refresh?force=true"
```

If you want a clean live-only view after adding OTX, set:
```env
INCLUDE_SAMPLE_DATA="false"
BOOTSTRAP_SAMPLE_DATA="false"
```

## REST API Endpoints
| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Application and source health summary |
| `GET` | `/api/v1/summary` | High-level dashboard metrics |
| `GET` | `/api/v1/indicators` | Filtered normalized indicators |
| `GET` | `/api/v1/trends` | Recent ingestion activity |
| `POST` | `/api/v1/refresh` | Manual source refresh |
| `GET` | `/` | Server-rendered dashboard |

## Screenshots / Demo Ideas
- Landing view with warning banner, source health cards, and recent indicator table.
- Demo the app without credentials first, then add an OTX key and run a live refresh.
- Filter by `severity=critical` or `indicator_type=hash` during a walkthrough.
- Show stale-data behavior by disabling a live key and demonstrating that cached data remains visible.
- Use `source=otx` to show the difference between bundled sample data and live feed data.

## Testing
Run:
```bash
.venv/bin/pytest
```

The tests cover:
- Sample and OTX normalization.
- Refresh caching and deduplicated upserts.
- Graceful handling of upstream failures without dropping cached indicators.
- Integration tests for core HTTP endpoints.

## Limitations
- Phase 1 includes only sample data plus one live connector.
- The UI is intentionally simple and server-rendered to keep the MVP easy to run locally.
- OTX schema handling is defensive and may need refinement if upstream fields change.
- The dashboard is optimized for local demo use, not large-scale production ingestion volumes.
- No authentication, multi-user support, export workflows, or deployment hardening are included yet.

## Future Improvements
- Add AbuseIPDB and VirusTotal read-only connectors.
- Improve tag/category harmonization and cross-source deduplication.
- Add richer drill-down views, retention controls, and export/report generation.
- Add CI, Docker packaging, and deployment notes.
- Add optional alerting for stale sources and high-severity changes.

## Suggested Demo Flow
1. Run the dashboard in sample mode with no API keys.
2. Show summary cards, top indicators, and filter behavior.
3. Call `POST /api/v1/refresh?force=true` from the UI.
4. Configure OTX credentials and repeat the refresh to show a live source joining the cache.

## GitHub Upload Checklist
- Confirm `.env` is not staged.
- Do not commit `data/threat_dashboard.db`.
- If an API key was ever exposed in screenshots or terminal history, regenerate it before publishing.
- Push the repo only after `pytest` passes locally.

## Suggested Commit Message
`chore: polish defensive threat dashboard for GitHub release`
