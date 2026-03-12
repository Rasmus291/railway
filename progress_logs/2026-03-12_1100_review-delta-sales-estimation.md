# Review-Delta-Based Sales Estimation

**Date:** 2026-03-12 11:00  
**Goal:** Track review_count changes between scraping runs and use the delta to estimate sales (8% of buyers leave a review).

## Files touched
- `marketradar/app/models/product_snapshot.py` — added `review_count_changed`, `review_count_previous`, `review_count_delta` fields + delta computation in `create_from_scrape()`
- `marketradar/app/migrations/0006_review_count_delta_tracking.py` — new migration
- `marketradar/app/shared/sales_estimator.py` — added `estimate_sales_from_review_delta()`, updated `estimate_sales_for_product()` to prefer delta-based estimation, fixed `return 0,97` bug (tuple instead of float)

## Step-by-step actions

1. **ProductSnapshot model** — Added three new fields for review count change tracking (analogous to existing price/rank/rating tracking). Updated `create_from_scrape()` to compute and store review_count delta.

2. **Migration** — `makemigrations` → `0006_review_count_delta_tracking.py`, applied with `migrate`.

3. **Sales estimator** — 
   - New function `estimate_sales_from_review_delta(review_count_delta, days_between)` → returns `{period_sales, monthly_sales, days_between}`.
   - Updated `estimate_sales_for_product()`: queries the two most recent snapshots; if a positive review delta exists, uses delta-based estimation (monthly extrapolation). Falls back to static total-review estimation for new products.
   - **Bug fix:** `return 0,97` → `return 0.97` (was returning a tuple `(0, 97)` instead of float).

## Commands run + outputs

```
python manage.py makemigrations app --name review_count_delta_tracking
→ + Add field review_count_changed, review_count_delta, review_count_previous to productsnapshot

python manage.py migrate app
→ Applying app.0006_review_count_delta_tracking... OK

python -c "...estimate_sales(100, 4.5, '', '', None, None)..."
→ Static: 1212
→ Delta: {'period_sales': 125, 'monthly_sales': 536, 'days_between': 7}
→ Delta neg: None

python manage.py check --deploy → only standard security warnings, no model errors

Model field check → review_count_changed, review_count_previous, review_count_delta all present
```

## Verification
- ✅ Migration created and applied
- ✅ New model fields present
- ✅ Static estimation still works (1212 for 100 reviews)
- ✅ Delta estimation works (10 new reviews in 7 days → 125 period, 536 monthly)
- ✅ Negative/zero delta returns None (fallback to static)
- ✅ `0,97` bug fixed to `0.97`
- ✅ Django system checks pass

## Status: DONE

## Next steps
- Run a real scraping cycle to see delta tracking in action
- Consider adding `estimated_sales_delta` field to ProductSnapshot for history
- Consider exposing delta info in the API serializers
