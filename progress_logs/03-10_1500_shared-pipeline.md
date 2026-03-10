# 03-10_1500_shared-pipeline

## Goal
Create the shared data pipeline (`normalizer.py` + `filters.py`) so that all
scraped products pass through a central normalisation and filtering stage,
regardless of source connector.

## Files Touched
- `marketradar/app/shared/__init__.py` — NEW: package init, re-exports
- `marketradar/app/shared/normalizer.py` — NEW: text cleaning, price/currency/rating normalisation
- `marketradar/app/shared/filters.py` — NEW: filter registry + 4 built-in filters
- `marketradar/app/scrapers/base.py` — MODIFIED: `run()` now calls `normalize_products()` + `apply_filters()`

## Step-by-step
1. Read latest progress log for context continuity.
2. Created `shared/` package with `__init__.py`.
3. Implemented `normalizer.py`:
   - `normalize_product()` / `normalize_products()` — immutable transform
   - Helpers: `_clean_text` (HTML unescape, unicode NFC, whitespace collapse),
     `_normalize_price`, `_normalize_currency` (alias map → ISO 4217),
     `_clamp_rating` (0.0–5.0), `_positive_or_none`
4. Implemented `filters.py`:
   - Pluggable filter registry (`register_filter` / `apply_filters`)
   - 4 built-in filters: `remove_unnamed`, `remove_without_external_id`,
     `remove_negative_price`, `deduplicate_by_external_id`
   - New filters auto-apply to all data sources
5. Updated `BaseScraper.run()` to pipe through `normalize → filter` after `scrape()`.

## Commands Run
1. `python manage.py check` → System check identified no issues (0 silenced).
2. Smoke test DemoScraper through full pipeline:
   ```
   Found: 5, Success: True
   DEMO-001: Aloe Vera Saft Bio 1L (test) - 11.88 EUR
   DEMO-002: Vitamin D3 Tropfen 50ml (test) - 19.59 EUR
   ...
   ```

## Verification
- Django check passes
- DemoScraper.run() returns normalised products through the full pipeline
- Filter registry is extensible — `register_filter("name", fn)` adds new filters

## Status: DONE

## Next Steps
1. Add custom filters as needed (e.g. price range, availability)
2. Test with real SerpApi scraper (set SERPAPI_KEY)
3. `git add . && git commit -m "feat: shared data pipeline" && git push`
