# 03-10_1400_class-structure-setup

## Goal
Establish the full class structure from the Mermaid class diagram: Django models,
scraper system (base, registry, concrete scrapers), DRF serializers, ViewSets,
and function-based API views.

## Files Touched

### Models
- `marketradar/app/models/competitor.py` — NEW: Competitor model
- `marketradar/app/models/scrape_result.py` — NEW: ScrapeResult model
- `marketradar/app/models/products.py` — MODIFIED: Products → Product with full fields
- `marketradar/app/models/__init__.py` — MODIFIED: proper imports

### Scraper System
- `marketradar/app/scrapers/__init__.py` — NEW: package init
- `marketradar/app/scrapers/dataclasses.py` — NEW: ScrapedProduct, ScrapeReport
- `marketradar/app/scrapers/base.py` — NEW: BaseScraper (abstract)
- `marketradar/app/scrapers/registry.py` — NEW: ScraperRegistry (singleton + auto-discover)
- `marketradar/app/scrapers/serpapi_base.py` — NEW: SerpApiBaseScraper (abstract)
- `marketradar/app/scrapers/google_shopping.py` — NEW: GoogleShoppingScraper
- `marketradar/app/scrapers/amazon.py` — NEW: AmazonScraper
- `marketradar/app/scrapers/demo.py` — NEW: DemoScraper (fake data for testing)

### Serializers
- `marketradar/app/serializers/__init__.py` — NEW
- `marketradar/app/serializers/competitor.py` — NEW: CompetitorSerializer
- `marketradar/app/serializers/product.py` — NEW: ProductSerializer
- `marketradar/app/serializers/scrape_result.py` — NEW: ScrapeResultSerializer

### Views
- `marketradar/app/views/__init__.py` — NEW: package init
- `marketradar/app/views/viewsets.py` — NEW: CompetitorViewSet, ProductViewSet, ScrapeResultViewSet
- `marketradar/app/views/api.py` — NEW: trigger_scrape, trigger_scrape_async, available_scrapers, kpis, kpi_comparison, health

### Config
- `marketradar/app/urls.py` — NEW: DRF router + function view URLs
- `marketradar/urls.py` — MODIFIED: include app URLs under /api/
- `marketradar/app/admin/__init__.py` — MODIFIED: register all 3 models
- `marketradar/app/apps.py` — MODIFIED: name → marketradar.app, label → app
- `marketradar/settings.py` — MODIFIED: added rest_framework + marketradar.app
- `requirements.txt` — MODIFIED: added djangorestframework, django-filter, google-search-results

### Migrations
- `marketradar/app/migrations/0001_initial.py` — AUTO-GENERATED

## Commands Run
1. `pip install djangorestframework django-filter google-search-results` → OK
2. `python manage.py makemigrations app` → 0001_initial.py (Competitor, ScrapeResult, Product)
3. `python manage.py migrate` → OK
4. `python manage.py check` → System check identified no issues (0 silenced).

## Verification
- All models created and migrated successfully
- Django system check passes with 0 issues
- All classes from the Mermaid diagram are implemented

## Status: DONE

## Next Steps
1. Set `SERPAPI_KEY` in settings (or .env) to use Google Shopping / Amazon scrapers
2. `python manage.py createsuperuser` → access /admin/
3. `python manage.py runserver` → test API at /api/
4. `git add . && git commit -m "feat: establish class structure" && git push`
