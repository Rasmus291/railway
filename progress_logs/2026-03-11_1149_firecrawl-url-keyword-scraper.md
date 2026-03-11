# Progress Log - firecrawl-url-keyword-scraper

## Goal
Enable scraping with an arbitrary target URL and keyword by adding a new Firecrawl-based scraper class, registering it in the scraper registry, and exposing standard KPI output after synchronous scrape runs.

## Files Touched
- `marketradar/app/scrapers/base.py`
- `marketradar/app/scrapers/firecrawl.py`
- `marketradar/app/views/api.py`
- `marketradar/app/templates/app/scrape.html`
- `marketradar/settings.py`

## Step-by-step Actions
1. Reviewed scraper architecture (`BaseScraper`, `SerpApiBaseScraper`, `registry`) and scrape API flow.
2. Extended `BaseScraper.run()` to accept optional kwargs and safely pass only supported kwargs to each scraper implementation.
3. Added new scraper class `FirecrawlSiteScraper` in `marketradar/app/scrapers/firecrawl.py`.
4. Registered the new scraper with key `firecrawl_site` via module-level `registry.register(...)`.
5. Wired `target_url` through `trigger_scrape` and `trigger_scrape_async` in `api.py`.
6. Added standard competitor KPI block (`kpis`) to synchronous scrape response payload.
7. Added `target_url` input field in scrape page form and included it in request JSON payload.
8. Added Firecrawl settings keys in Django settings (`FIRECRAWL_API_KEY`, `FIRECRAWL_API_URL`, `FIRECRAWL_TIMEOUT_SECONDS`).

## Commands Run + Outputs
1. Configure Python environment (tool):
   - Result: Virtual environment detected (`.venv`), Python `3.13.12`.
2. `c:/Users/kasch/marketradar1/.venv/Scripts/python.exe manage.py check; c:/Users/kasch/marketradar1/.venv/Scripts/python.exe -c "import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','marketradar.settings'); import django; django.setup(); from marketradar.app.scrapers.registry import registry; print(sorted(registry.list_all().keys()))"`
   - Output:
     - `System check identified no issues (0 silenced).`
     - `['amazon_de', 'demo', 'ebay_de', 'firecrawl_site', 'google_shopping']`
3. `Get-Date -Format "yyyy-MM-dd_HHmm"`
   - Output: `2026-03-11_1149`

## Verification
- Django system checks pass.
- New scraper key `firecrawl_site` appears in auto-discovered scraper registry list.
- API now accepts and forwards `target_url` to scrapers that support it.
- Sync scrape response now includes standard KPI summary block for selected competitor.

## Status
DONE

## Next Step
Set `FIRECRAWL_API_KEY` and `SERPAPI_KEY` in `.env`, then run a scrape using scraper key `firecrawl_site` with both `query` (keyword) and `target_url`.
