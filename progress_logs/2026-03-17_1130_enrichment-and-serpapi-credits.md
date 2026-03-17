# Enrichment Checkbox + SerpApi Credit Display

**Datum:** 2026-03-17 11:30  
**Status:** DONE

## Goal
1. Enable seller/brand enrichment from the scrape UI (auto-checked for Amazon)
2. Display SerpApi credit usage on the scrape page

## Files Touched
- `marketradar/app/views/api.py` — added `serpapi_account` endpoint (GET `/api/serpapi-account/`)
- `marketradar/app/views/__init__.py` — export `serpapi_account`
- `marketradar/app/urls.py` — route for `serpapi-account/`
- `marketradar/app/templates/app/scrape.html` — enrichment checkbox + credits widget

## Changes

### 1. Enrichment Checkbox
- Added "Seller/Brand Enrichment (1 Credit/Produkt)" checkbox to scrape form
- Auto-checks when an Amazon platform is selected (scraper_key contains "amazon")
- Frontend sends `enrich_details: true/false` in the scrape payload
- Backend already supports it — no backend change needed

### 2. SerpApi Credits Display
- New `/api/serpapi-account/` endpoint fetches `https://serpapi.com/account.json`
- Returns: plan_name, searches_per_month, total_searches_left, this_month_usage
- Scrape page shows a "SerpApi Credits" box with:
  - Plan name, usage count, remaining credits
  - Color-coded progress bar (green/yellow/red based on usage %)
- Auto-refreshes 2s after each scrape completes

## Verification
```
python manage.py check → 0 issues
GET /api/serpapi-account/ → 200 {"plan_name":"Free Plan","searches_per_month":250,"total_searches_left":132,"this_month_usage":118}
GET /scrape/ → all new elements (serpapi-credits, scrape-enrich, enrich_details, loadSerpApiCredits) FOUND
```

## Next Steps
- Open http://localhost:8000/scrape/ to visually verify credits and enrichment checkbox
- Run an Amazon scrape with enrichment enabled to populate seller/brand data
