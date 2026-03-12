# 30-Day Rolling Sales Estimation

**Date:** 2026-03-12 11:30  
**Goal:** Add a 30-day rolling average sales estimation based on review count changes, displayed as a separate `estimated_sales_30d` column.

## Files touched
- `marketradar/app/models/products.py` — added `estimated_sales_30d` field
- `marketradar/app/migrations/0007_estimated_sales_30d.py` — new migration
- `marketradar/app/shared/sales_estimator.py` — added `estimate_sales_30d_rolling()` function
- `marketradar/app/views/api.py` — import + call 30d estimation in all 3 scrape views; **fixed estimation order** (snapshot now created before estimation so deltas are available)
- `marketradar/app/serializers/product.py` — added `estimated_sales_30d` to ProductSerializer fields
- `marketradar/app/serializers/product_snapshot.py` — added `review_count_changed`, `review_count_previous`, `review_count_delta` to ProductSnapshotSerializer fields

## Step-by-step actions

1. **Product model** — Added `estimated_sales_30d` (PositiveIntegerField, nullable) to show alongside `estimated_sales`.

2. **Migration** — `0007_estimated_sales_30d` created and applied.

3. **`estimate_sales_30d_rolling(product)`** — Queries all snapshots within last 30 days, computes total_delta (newest - oldest review_count), extrapolates to 30 days: `(delta / 0.08) × (30 / days)`. Returns None if <2 snapshots or no positive growth.

4. **Views fix (critical)** — Reordered in all 3 scrape endpoints:
   - **Before:** estimate → snapshot (estimation couldn't use latest delta)
   - **After:** snapshot → estimate (delta from just-created snapshot is now usable)
   - Added `estimate_sales_30d_rolling()` call, saving to `estimated_sales_30d`.

5. **Serializers** — Exposed new fields for API consumers.

## Commands run + outputs

```
python manage.py makemigrations app --name estimated_sales_30d → OK
python manage.py migrate app → OK
python manage.py check → System check identified no issues (0 silenced).
Import test → all imports OK
Delta test → 20 reviews in 14 days → 250 period sales, 536 monthly
```

## Verification
- ✅ Migration created and applied
- ✅ `estimated_sales_30d` field present on Product
- ✅ `estimate_sales_30d_rolling()` works correctly
- ✅ All 3 view functions updated (trigger_scrape, trigger_scrape_async, quick_scrape)
- ✅ Estimation order fixed: snapshot → estimate
- ✅ Serializers updated
- ✅ Django system checks pass

## Status: DONE

## Next steps
- Run multiple scraping cycles to accumulate snapshots and verify 30d estimation
- Consider adding `estimated_sales_30d` to the HTML product tables
- Consider adding a column tooltip explaining the estimation method used (static vs. delta)
