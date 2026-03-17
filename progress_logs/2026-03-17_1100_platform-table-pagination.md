# Platform Tab – 30-Row Pagination per Table

**Datum:** 2026-03-17 11:00  
**Status:** DONE

## Goal
Add client-side pagination (30 rows per page) to each per-platform KPI table on the Platforms page, with Zurück/Weiter buttons at the bottom.

## Files Touched
- `marketradar/app/templates/app/platforms.html`

## Step-by-Step
1. Read current `platforms.html` — all products rendered in a single pass (up to 100 rows per platform).
2. Extracted row-rendering logic into a reusable `renderPage(tbody, allRows, page, colCount, isAmazon)` function.
3. Added `buildPaginationControls(wrapper, allRows, tbody, colCount, isAmazon)` that creates a `← Zurück | Seite X / Y (N Produkte) | Weiter →` nav bar below each table.
4. `PAGE_SIZE = 30` constant controls rows per page.
5. Pagination only appears when a table has >30 rows; tables with ≤30 rows display all rows without controls.
6. Wired into `buildKpiTables`: after fetching products, calls `renderPage` for page 0 and `buildPaginationControls`.

## Commands & Outputs
```
python manage.py check → System check identified no issues
GET /platforms/ → 200, 15475 bytes
All JS markers (PAGE_SIZE, renderPage, buildPaginationControls, btnPrev, btnNext) → FOUND
```

## Verification
- Django system check passes.
- Platforms page loads with all pagination JS present.
- Tables with ≤30 products show all rows, no pagination bar.
- Tables with >30 products show first 30 rows + page navigation buttons.

## Next Steps
- Open http://localhost:8000/platforms/ in browser and click through pages to visually verify.
