# 03-11_1530 – Debug Panel (Dev-Only Admin UI)

## Goal
Add a lightweight, easily removable debug/admin panel to the UI that shows:
- Active scraping configurations (registered scrapers, which competitors use them)
- Scrape results: counts, success/fail rates, recent history
- What data fields are scraped (ScrapedProduct fields + raw API fields)
- Provider/API metrics (success rates, last scrape times, duration)
- Pipeline configuration (normalizer → filters → categorizer flow)
- System configuration (Django settings relevant to scraping)

## Files Created
| File | Purpose |
|------|---------|
| `marketradar/app/views/debug_panel.py` | Page view + JSON API endpoint `/api/debug-panel/` |
| `marketradar/app/templates/app/debug_panel.html` | 7-tab debug panel UI (extends `base.html`) |

## Files Modified (all changes marked with `# DEBUG-PANEL`)
| File | Change |
|------|--------|
| `marketradar/app/views/__init__.py` | 2 lines: import + `__all__` entries |
| `marketradar/urls.py` | 4 lines: imports + 2 URL routes |
| `marketradar/app/templates/app/base.html` | 2 lines: sidebar link |

## Removal Instructions
All debug panel code is tagged with `# DEBUG-PANEL` comments. To remove:
1. Delete `marketradar/app/views/debug_panel.py`
2. Delete `marketradar/app/templates/app/debug_panel.html`
3. Remove all lines containing `# DEBUG-PANEL` from:
   - `marketradar/app/views/__init__.py`
   - `marketradar/urls.py`
   - `marketradar/app/templates/app/base.html`

## Steps
1. Reviewed latest progress log and full codebase (scrapers, models, views, templates, shared pipeline)
2. Created `views/debug_panel.py` with a page view and a comprehensive JSON API endpoint
3. Created `templates/app/debug_panel.html` — 7-tab panel (Overview, Scrapers, Pipeline, Data & Fields, Recent Scrapes, Competitors, Config)
4. Wired imports in `views/__init__.py` with `# DEBUG-PANEL` markers
5. Added URL routes `/debug/` and `/api/debug-panel/` in `urls.py` with markers
6. Added sidebar link in `base.html` with marker (visually separated at bottom)

## Verification
```
> python manage.py check
System check identified no issues (0 silenced).

> (import test)
Views import OK
page-debug-panel: /debug/
debug-panel-api: /api/debug-panel/

> (API response test)
Status: 200
Scrapers: 4 (amazon_de, demo, ebay_de, google_shopping)
Pipeline filters: [remove_unnamed, remove_without_external_id, remove_negative_price, deduplicate_by_external_id, lavita_keywords]
Total products: 15, Total scrapes: 6
Config keys: DEBUG, SCRAPER_MAX_RETRIES, SCRAPER_RETRY_DELAY, SCRAPER_RATE_LIMIT_SECONDS, SCRAPER_MAX_PAGES, DATABASE_ENGINE
```

## Debug Panel Tabs
1. **Übersicht** — Top-level stats (products, scrapes, raw records, KPIs, price stats)
2. **Scrapers** — Cards per registered scraper (key, engine, class, competitors, success rate bar)
3. **Pipeline** — Visual flow diagram (Raw → parse → normalize → filters → categorize → output)
4. **Daten & Felder** — ScrapedProduct dataclass fields, raw API sample, products per competitor
5. **Letzte Scrapes** — Table of last 20 scrape runs with status, counts, duration, errors
6. **Competitors** — All competitors with scraper assignment, active status, product/scrape counts
7. **Konfiguration** — Safe subset of Django settings (debug, retry, rate-limit, pagination)

Auto-refreshes every 30 seconds.

## Status: DONE

## Next Steps
- Run `python manage.py runserver 8000` and visit `http://localhost:8000/debug/`
- To remove: delete 2 files + grep for `# DEBUG-PANEL` and remove those lines
