# Progress Log - page-limit-all-pages-option

## Goal
Add a user-selectable scrape depth so users can choose how many result pages to scrape, including an "all available pages" option (up to a safe maximum).

## Files Touched
- `marketradar/app/scrapers/serpapi_base.py`
- `marketradar/app/views/api.py`
- `marketradar/app/templates/app/scrape.html`
- `marketradar/settings.py`

## Step-by-step Actions
1. Added per-request pagination control to `SerpApiBaseScraper`.
2. Implemented `set_max_pages(...)` with support for integer values and `'all'`.
3. Added hard safety cap setting `SCRAPER_HARD_MAX_PAGES`.
4. Extended scrape API endpoints to accept `page_limit` from request payload.
5. Applied `page_limit` to scraper instances when supported.
6. Added `Seitenumfang` dropdown to scrape form UI and included `page_limit` in payload.

## Commands Run + Outputs
1. `c:/Users/kasch/marketradar1/.venv/Scripts/python.exe manage.py check; c:/Users/kasch/marketradar1/.venv/Scripts/python.exe -c "import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','marketradar.settings'); import django; django.setup(); from marketradar.app.scrapers.google_shopping import GoogleShoppingScraper; s=GoogleShoppingScraper(); s.set_max_pages('all'); print('max_pages_all=', s._max_pages()); s.set_max_pages('3'); print('max_pages_3=', s._max_pages())"`
   - Output:
     - `System check identified no issues (0 silenced).`
     - `max_pages_all= 50`
     - `max_pages_3= 3`
2. `Get-Date -Format "yyyy-MM-dd_HHmm"`
   - Output: `2026-03-11_1201`

## Verification
- Scraper pagination limit can now be set per run.
- `'all'` mode resolves to `SCRAPER_HARD_MAX_PAGES` (default 50).
- Django checks pass.

## Status
DONE

## Next Step
Test from UI with scraper `firecrawl_site`, a keyword, target URL, and each page-limit option (`1`, `3`, `10`, `all`) to verify expected result volume and runtime.
