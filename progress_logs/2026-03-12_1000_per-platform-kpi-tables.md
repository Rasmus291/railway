# 2026-03-12_1000 – Per-Platform KPI Tables on Plattformen Page

## Goal
Add one empty KPI table per platform to the "Plattformen" tab, as placeholder
for future KPI visualisation.

## Files Touched
- `marketradar/app/templates/app/platforms.html` – Added `<div id="platform-kpi-tables">` container and `buildKpiTables()` function
- `marketradar/app/templates/app/products.html` – Reverted platform fetch to original (removed KPI table code that was briefly added here)

## Step-by-step Actions

1. Initially added KPI tables to products.html.
2. Moved to platforms.html per user request.
3. Added `<div id="platform-kpi-tables">` below the platform list table.
4. Replaced aggregate KPI columns with per-product KPI columns:
   Eigen ID | Produktname | Firmenname | Preis | Ø Bewertung | Anz. Bewertungen | Rank | BSR* | Gesch. Verkäufe
5. BSR column only rendered for Amazon (detected via `scraper_key` containing "amazon").
6. Each table fetches `/api/products/?platform={id}` and renders product rows.
7. Available fields mapped: `name`, `price`, `rating`, `review_count`, `rank`, `seller_name`/`brand_name`.
8. Missing fields: Eigen ID → "TODO", BSR → reads `extra_data.bsr` (if present, else "–"), Gesch. Verkäufe → "–".
9. Reverted products.html to its original platform-fetch logic (no KPI code).

## Commands Run + Outputs

```
GET /platforms/ → 200 — contains: platform-kpi-tables, buildKpiTables, KPIs, kpi-table ✓
GET /products/  → 200 — CLEAN, no KPI tables ✓
```

## Verification
- ✅ Platforms page loads with KPI tables (HTTP 200)
- ✅ Products page clean — no KPI remnants
- ✅ Tables auto-discover platforms from API
- ✅ No existing functionality changed

## Status: DONE

## Next Steps
- User will specify which KPI data should populate these tables
- Wire up KPI data fetch (likely from `/api/kpi-snapshots/`) into the table rows
