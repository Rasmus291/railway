# Progress Log – 2025-01-10 – Environment, Retry, KPI Snapshot

## Completed Steps

### Step 4: Environment Configuration (.env)
- Installed `python-dotenv~=1.2`
- Created `.env` with real secrets (SECRET_KEY, SERPAPI_KEY, DEBUG, ALLOWED_HOSTS)
- Created `.env.example` with placeholder values for team reference
- Updated `settings.py` to use `load_dotenv()` + `os.getenv()` for all secrets
- Created `.gitignore` (protects `.env`, `__pycache__`, `.venv`, `db.sqlite3`, etc.)
- Added `python-dotenv~=1.2` to `requirements.txt`

### Step 5: Scraper Retry & Rate-Limiting
- Rewrote `scrapers/serpapi_base.py` with:
  - **Exponential back-off retry**: configurable via `SCRAPER_MAX_RETRIES` (default 3) and `SCRAPER_RETRY_DELAY` (default 2s, doubles per attempt)
  - **Process-wide rate-limiter**: ensures `SCRAPER_RATE_LIMIT_SECONDS` (default 1s) between SerpApi calls using `threading.Lock`
  - **Error detection**: raises on SerpApi `"error"` key (quota/auth failures)
  - **Logging**: INFO on success, WARNING on retryable failure, ERROR after exhaustion
- Added `SCRAPER_MAX_RETRIES`, `SCRAPER_RETRY_DELAY`, `SCRAPER_RATE_LIMIT_SECONDS` to `.env`, `.env.example`, and `settings.py`

### Step 2: KPI Snapshot Model
- Created `models/kpi_snapshot.py` with fields:
  - `competitor` (FK), `product_count`, `avg_price`, `min_price`, `max_price`, `avg_rating`, `total_reviews`, `scrape_result` (OneToOne), `captured_at`
  - `Meta.ordering = ["-captured_at"]`, composite index on `(competitor, -captured_at)`
  - Factory method `create_from_competitor(competitor, scrape_result)` aggregates current product data
- Created `serializers/kpi_snapshot.py` (read-only, includes `competitor_name`)
- Added `KPISnapshotViewSet` in viewsets with `/latest/` action (most recent snapshot per competitor)
- Registered at `/api/kpi-snapshots/`
- Registered in admin with readonly fields
- Migration `0002_kpisnapshot` created and applied

## New API Endpoints
| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/kpi-snapshots/` | List all KPI snapshots |
| GET | `/api/kpi-snapshots/<id>/` | Single snapshot detail |
| GET | `/api/kpi-snapshots/latest/` | Most recent per competitor |

## Files Changed
- `marketradar/settings.py` — dotenv integration + scraper settings
- `marketradar/app/scrapers/serpapi_base.py` — retry + rate-limiting
- `marketradar/app/models/kpi_snapshot.py` — NEW
- `marketradar/app/models/__init__.py` — added KPISnapshot export
- `marketradar/app/serializers/kpi_snapshot.py` — NEW
- `marketradar/app/serializers/__init__.py` — added KPISnapshotSerializer
- `marketradar/app/views/viewsets.py` — added KPISnapshotViewSet
- `marketradar/app/views/__init__.py` — added KPISnapshotViewSet export
- `marketradar/app/urls.py` — registered kpi-snapshots router
- `marketradar/app/admin/__init__.py` — registered KPISnapshotAdmin
- `requirements.txt` — added python-dotenv~=1.2
- `.env` / `.env.example` — added scraper settings
- `.gitignore` — NEW
- `marketradar/app/migrations/0002_kpisnapshot.py` — NEW
