# 03-10_1530_e2e-test-profile-unittests

## Goal
1. End-to-end test of the full scrape pipeline (Scraper → Normalize → Filter → DB)
2. Add competitor profile endpoint (`/api/competitors/<id>/profile/`)
3. Write unit tests for normalizer, filters, and registry

## Files Touched
- `marketradar/app/views/viewsets.py` — MODIFIED: added `profile` action to CompetitorViewSet
- `marketradar/app/tests/__init__.py` — NEW: package init
- `marketradar/app/tests/test_normalizer.py` — NEW: 16 tests for normalizer
- `marketradar/app/tests/test_filters.py` — NEW: 7 tests for filters
- `marketradar/app/tests/test_registry.py` — NEW: 6 tests for ScraperRegistry
- `marketradar/settings.py` — MODIFIED: added SERPAPI_KEY

## Step-by-step
1. Read latest progress log for context.
2. Created test Competitor "Demo Shop" (id=1).
3. Ran DemoScraper end-to-end: scrape → normalize → filter → DB upsert.
   - Result: 5 products created, ScrapeResult id=1, all persisted correctly.
4. Added `CompetitorViewSet.profile()` action:
   - Returns: pricing (avg/min/max), rating stats, category breakdown, last scrape.
   - Available at: GET `/api/competitors/<id>/profile/`
5. Created 30 unit tests across 3 test files:
   - `test_normalizer.py`: HTML unescape, whitespace, price, currency, rating, review_count, immutability
   - `test_filters.py`: unnamed removal, no-ID removal, negative price, duplicates, empty list
   - `test_registry.py`: register/get, get_instance, list_all, unknown key, auto-discover, run
6. Ran all tests: 30/30 passed in 0.008s.

## Commands Run
1. `python manage.py shell -c "..."` → Created Competitor "Demo Shop" (id=1)
2. `python manage.py shell -c "..."` → End-to-end scrape: 5 new products, ScrapeResult created
3. `python manage.py test marketradar.app.tests -v2` → 30 tests OK

## Verification
- End-to-end pipeline works: DemoScraper → normalize → filter → DB
- Profile endpoint added
- All 30 unit tests pass

## Status: DONE

## Next Steps
1. `python manage.py runserver` → test `/api/competitors/1/profile/` in browser
2. Test real SerpApi scrapers (google_shopping, amazon_de)
3. Add KPISnapshot model for historical tracking
4. Set up scheduled scraping (Celery/cron)
5. `git add . && git commit -m "feat: e2e test, competitor profile, unit tests" && git push`
