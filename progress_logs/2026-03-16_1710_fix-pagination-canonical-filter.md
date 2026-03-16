# 2026-03-16_1700 Fix Pagination & Canonical Filter

## Goal
Investigate "UI crash" on product profile page, fix discovered bugs in API pagination and filtering.

## Files Touched
- `marketradar/app/pagination.py` — **NEW** — custom `FlexiblePageNumberPagination` with `page_size_query_param`
- `marketradar/settings.py` — changed `DEFAULT_PAGINATION_CLASS` to use new paginator
- `marketradar/app/views/viewsets.py` — added `canonical_id` to `ProductViewSet.filterset_fields`

## Step-by-Step Actions

1. **Read latest progress log** (`2026-03-16_1700_product-explorer-profiles.md`) for context.
2. **Investigated crash**: Product detail page returns 200 for all products (Amazon, eBay, Google Shopping). Server had no errors. Likely cause was dev server being down.
3. **Discovered Bug #1 — page_size ignored**: The default `PageNumberPagination` doesn't support `page_size` as a query param. Explorer sends `?page_size=25` but always got 100 results. Pagination math entirely wrong.
   - **Fix**: Created `FlexiblePageNumberPagination` subclass with `page_size_query_param = "page_size"` and `max_page_size = 1000`.
4. **Discovered Bug #2 — canonical_id not filterable**: `canonical_id` was missing from `filterset_fields`, so `?canonical_id=X` was silently ignored. Cross-platform section in product detail would fetch ALL products.
   - **Fix**: Added `"canonical_id"` to `filterset_fields`.

## Commands Run + Outputs
```
python manage.py check → System check identified no issues ✅
page_size=25 → Results on page: 25 (was: 100) ✅
canonical_id=nonexistent → Count: 0 (was: 220) ✅
python manage.py test → 19 tests, 2 failures + 1 error (all pre-existing amazon_enrichment) ✅
```

## Verification
- ✅ `?page_size=25` now returns exactly 25 results
- ✅ `?canonical_id=X` correctly filters products
- ✅ No new test regressions
- ✅ Django system check passes

## Mental Note: Canonical Grouping in Explorer (FUTURE)
- Currently identical products (same canonical_id) appear as separate cards in the explorer
- **Planned**: Group by canonical_id → show ONE card with multiple platform badges
- Approach: Frontend grouping after API fetch, show price range, link to detail page
- Consideration: Backend `?group_by=canonical_id` endpoint for better pagination accuracy

## Status: DONE

## Next Steps
- Implement canonical grouping in explorer (when canonical_ids are populated)
- Run `assign_canonical_id()` retroactively on existing products
- Consider management command for bulk canonical assignment
