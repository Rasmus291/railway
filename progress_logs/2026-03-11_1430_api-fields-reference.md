# API-Felder Referenz im Debug Panel

**Goal:** Add per-provider API field tables (Amazon, eBay, Google Shopping) to the Debug Panel so the team can see exactly which KPIs are available from each SerpAPI source.

## Files touched

| File | Action |
|------|--------|
| `views/debug_panel.py` | Added `_PROVIDERS` data structure + passed to template context |
| `templates/app/debug_panel.html` | Added "API-Felder" tab with server-side rendered provider tables |
| `views/pages.py` | Removed standalone `api_fields` view + `_PROVIDERS` (moved to debug_panel) |
| `views/__init__.py` | Removed `api_fields` export |
| `marketradar/urls.py` | Removed `/api-fields/` route |
| `templates/app/base.html` | Removed sidebar link for API-Felder |
| `templates/app/api_fields.html` | DELETED (content merged into debug_panel.html) |
| `models/platform.py` | Added `db_table = "app_competitor"` to Meta (legacy table name fix) |
| `models/scrape_result.py` | Added `db_column="competitor_id"` on platform FK |
| `models/kpi_snapshot.py` | Added `db_column="competitor_id"` on platform FK |
| `models/products.py` | Added `db_column="competitor_id"` on platform FK |
| `migrations/0002_alter_platform_table.py` | Auto-generated, faked (table already correct) |
| `migrations/0003_alter_*_platform.py` | Auto-generated, faked (columns already correct) |

## Also fixed (pre-existing DB mismatch from Competitor → Platform rename)

- DB table `app_competitor` was not renamed to `app_platform` — fixed via `db_table`
- FK columns `competitor_id` were not renamed to `platform_id` — fixed via `db_column`
- Missing `app_brand` table — created via SQL
- Missing `seller_name` column in `app_product` — added via SQL ALTER

## Step-by-step

1. Read latest progress log for context continuity.
2. Examined all three scrapers to catalogue every SerpAPI field.
3. Initially created a standalone `/api-fields/` page.
4. Per user request, moved everything into the Debug Panel as a new tab.
5. Added `_PROVIDERS` data to `debug_panel.py`, passed as template context.
6. Added "API-Felder" tab button + server-side rendered tables in `debug_panel.html`.
7. Reuses existing debug-panel CSS classes (`.debug-table`, `.badge-*`).
8. Removed standalone page: view, URL route, sidebar link, template file.
9. Verified with `manage.py check` and live page load.

## Commands run + outputs

```
python manage.py check --no-color
-> System check identified no issues (0 silenced).

python manage.py runserver 8000
-> Server started without errors.

Verified HTML contains: tab-api-fields=True, Amazon DE=True, eBay DE=True,
Google Shopping=True, asin=True, product_id=True, extracted_price=True
```

## Verification

- [x] `manage.py check` passes
- [x] Dev server starts without errors
- [x] Debug Panel loads with new "API-Felder" tab
- [x] Tab shows 3 provider tables (Amazon 17, eBay 16, Google Shopping 15 fields)
- [x] Each field shows: SerpAPI name, internal mapping, type, category badge, description
- [x] Standalone `/api-fields/` route removed, sidebar link removed
- [x] No sidebar link clutter — accessible only from Debug Panel

## Status: DONE

## Next steps

- Git commit
- Extend tables when new fields are discovered in raw SerpAPI responses
