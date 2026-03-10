# Progress Log: RawScrapeData Model + Two-Stage Scrape Pipeline

**Date:** 2026-03-10 16:00  
**Status:** DONE

## Goal
Add a `RawScrapeData` model to store complete, unprocessed JSON from scrapers (Stage 1) before writing selected fields into the `Product` table (Stage 2). Also: recreate `.venv` with Python 3.13 (Django 6.0 requires Python 3.12+).

## Files Touched
1. `marketradar/app/models/raw_scrape_data.py` — **NEW** — `RawScrapeData` model
2. `marketradar/app/models/__init__.py` — added `RawScrapeData` import/export
3. `marketradar/app/scrapers/dataclasses.py` — added `raw_item` field to `ScrapedProduct`
4. `marketradar/app/scrapers/demo.py` — populates `raw_item` with demo data
5. `marketradar/app/scrapers/amazon.py` — populates `raw_item` with raw SerpApi item
6. `marketradar/app/scrapers/google_shopping.py` — populates `raw_item` with raw SerpApi item
7. `marketradar/app/views/api.py` — two-stage logic: raw persist → product upsert (both sync + async views)
8. `marketradar/app/shared/normalizer.py` — carry `raw_item` through normalisation
9. `marketradar/app/migrations/0002_rawscrapedata.py` — auto-generated migration

## Steps
1. Created `RawScrapeData` model with fields: `scrape_result` (FK), `external_id`, `raw_data` (JSONField), `scraped_at`
2. Registered model in `__init__.py`
3. Added `raw_item: dict` field to `ScrapedProduct` dataclass
4. Updated all 3 scrapers (demo, amazon, google_shopping) to populate `raw_item`
5. Updated `trigger_scrape()` and `trigger_scrape_async()` views to persist `RawScrapeData` before product upsert
6. Fixed `normalizer.py` to carry `raw_item` through normalization (was creating new ScrapedProduct without it)
7. Deleted old `.venv` (Python 3.11), recreated with Python 3.13
8. Installed dependencies from `requirements.txt`
9. Ran `makemigrations` + `migrate`

## Commands Run + Outputs
```
py -3.13 -m venv .venv                              → OK
pip install -r requirements.txt                     → django-6.0.3, drf-3.16.1, etc.
python manage.py makemigrations                     → 0002_rawscrapedata.py
python manage.py migrate                            → OK
python manage.py shell -c "<integration test>"      → 5 RawScrapeData + 5 Products, ALL OK
```

## Verification
- Demo scraper produces 5 `RawScrapeData` entries with complete JSON
- 5 `Product` entries created via upsert (unchanged behaviour)
- `raw_item` survives through normalizer + filters pipeline

## Next Steps
- Write a new SerpApi scraper (e.g. eBay)
- Add admin view for `RawScrapeData` to browse raw data
- Add processing logic to re-derive `Product` fields from `RawScrapeData`
