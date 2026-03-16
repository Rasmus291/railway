# 2026-03-16 Generic Website Scraping + Add-Website Feature

## Goal
Allow users to add any website URL via the app UI and immediately start scraping it by keyword — without code changes.

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py` — NEW: Generic Firecrawl-based scraper for any website
- `marketradar/app/scrapers/shop_apotheke.py` — NEW: Shop-Apotheke-specific scraper
- `marketradar/app/scrapers/rewe.py` — NEW: REWE-specific scraper
- `marketradar/app/views/api.py` — Added `add_website` endpoint + `website_url` fallback for target_url
- `marketradar/app/views/__init__.py` — Export `add_website`
- `marketradar/app/urls.py` — Route for `POST /api/add-website/`
- `marketradar/app/templates/app/scrape.html` — "Neue Website hinzufügen" form

## How It Works

### Adding a Website
1. User goes to Scrape page → "Neue Website hinzufügen" section
2. Enters URL (e.g. `https://www.dm.de`) + optional name
3. `POST /api/add-website/` creates a Platform with `scraper_key=firecrawl_search`
4. New platform immediately appears in the platform dropdown
5. User selects it, enters keyword, scrapes

### Generic Scraper (firecrawl_search)
- Tries 8 common search URL patterns for the website
- First pattern that returns products wins
- Firecrawl extracts structured product data via JSON schema
- Multi-page support

### Pipeline Integration
- `trigger_scrape()` and `trigger_scrape_async()` now auto-inject `platform.website_url` as `target_url` fallback
- No need to paste URL every time — it's stored on the Platform

## Verification
- ✅ 10 scrapers registered
- ✅ Django system check: no issues
- ✅ `POST /api/add-website/` routed correctly
- ✅ UI form with auto-refresh of platform dropdown

## Status: DONE
