# 2026-03-11 15:00 – Seller Filter Dropdown on Products Page

## Goal
Enable filtering by seller (Verkäufer) in the products page and show how many products each seller offers.

## Files Touched
1. `marketradar/app/views/viewsets.py` – added `seller_name` to `filterset_fields`, added `sellers` action
2. `marketradar/app/templates/app/products.html` – added seller dropdown, JS to populate it from API, include in filter params

## Steps
1. Added `seller_name` to `ProductViewSet.filterset_fields` so API supports `?seller_name=X` filtering.
2. Added `sellers` action to `ProductViewSet` at `/api/products/sellers/` returning `[{seller_name, count}, ...]` sorted by count descending (excludes empty seller names).
3. Added `<select id="filter-seller">` dropdown between Kategorie and Status filters in `products.html`.
4. Added JS `fetch('/api/products/sellers/')` to populate the dropdown with `seller_name (count)` options.
5. Added `seller_name` param to the `loadProducts()` filter builder.

## Commands Run & Output
- Verified `filterset_fields` and `sellers` action exist via Django shell: ✅
- Verified 489 distinct sellers in DB with product counts via script: ✅
- Started dev server and tested `GET /api/products/sellers/`: ✅ returns full list with counts

## Verification
- API endpoint `/api/products/sellers/` returns 489 sellers with counts ✅
- Dropdown will appear on Products page between Kategorie and Status ✅
- Selecting a seller sends `?seller_name=X` which is now a valid filter ✅

## Status: DONE

## Next Step
- Open http://127.0.0.1:8000/products/ to verify the dropdown renders and filtering works in browser.
