# Option C: Brand + Seller + Platform Rename

**Goal:** Rename `Competitor` → `Platform`, add `Brand` model, add `seller_name` + `brand` FK on `Product`.

## Files touched

### Models
- `models/brand.py` — NEW: Brand model (name, description, timestamps)
- `models/platform.py` — RENAMED from `competitor.py`, class `Platform`
- `models/products.py` — Added `brand` FK (nullable) + `seller_name` CharField
- `models/scrape_result.py` — FK field renamed `competitor` → `platform`
- `models/kpi_snapshot.py` — FK field renamed `competitor` → `platform`, factory method `create_from_platform()`
- `models/__init__.py` — Exports Brand, Platform (no more Competitor)

### Serializers
- `serializers/brand.py` — NEW: BrandSerializer
- `serializers/platform.py` — RENAMED from `competitor.py`, class PlatformSerializer
- `serializers/product.py` — Added `platform_name`, `brand_name`, `seller_name`
- `serializers/scrape_result.py` — Field `platform_name`
- `serializers/kpi_snapshot.py` — Field `platform_name`
- `serializers/__init__.py` — Exports BrandSerializer, PlatformSerializer

### Views
- `views/viewsets.py` — `PlatformViewSet` (was CompetitorViewSet), all queries use `platform`
- `views/pages.py` — `platforms()` view (was `competitors()`), renders `platforms.html`
- `views/__init__.py` — Imports PlatformViewSet, platforms (was CompetitorViewSet, competitors)
- `views/api.py` — Already used Platform (Karian's file, not modified)

### Admin
- `admin/__init__.py` — BrandAdmin, PlatformAdmin (was CompetitorAdmin), ProductAdmin with brand/seller

### URLs
- `app/urls.py` — Router: `platforms/` with PlatformViewSet (was `competitors/`)
- `marketradar/urls.py` — HTML page: `/platforms/` (was `/competitors/`)

### Templates
- `base.html` — Sidebar: "🏢 Plattformen" link to `page-platforms`
- `dashboard.html` — "Aktive Plattformen", "Plattform-Vergleich"
- `products.html` — Filter label "Plattform", API `/api/platforms/`, field `platform_name`
- `scrape.html` — Label "Plattform *", API `/api/platforms/`, payload `platform_id`
- `scrape_results.html` — Filter "Plattform", API `/api/platforms/`, field `platform_name`
- `kpi_snapshots.html` — "je Plattform", API `/api/platforms/`, field `platform_name`
- `platforms.html` — RENAMED from `competitors.html`

### Other
- `print_kpis.py` — Uses Platform instead of Competitor
- `signals.py` — Already used `platform` (no change needed)

## Migrations
- Deleted all old migrations (0001–0004)
- Fresh `0001_initial.py` with Brand, Platform, Product (brand FK + seller_name), ScrapeResult, KPISnapshot, RawScrapeData
- DB reset (SQLite), re-created platforms + superuser

## Verification
- `python manage.py migrate` ✓
- `GET /api/platforms/` returns 3 platforms ✓
- Dashboard loads at `/` ✓
- Dev server running without errors ✓

## Status: DONE

## Next steps
- Re-scrape all 3 platforms (DB is empty after reset)
- Populate `seller_name` from extra_data during scrapes
- Brand extraction logic (parse brand from product name)
- Git commit
