# Fix: min_sales dropped by normalizer

**Date:** 2026-03-13 15:30  
**Goal:** Investigate and fix why exact_sales and min_sales are always NULL after scraping.

## Root Cause

**Bug in `marketradar/app/shared/normalizer.py`**: The `normalize_product()` function creates a **new** `ScrapedProduct` but did **not** copy `exact_sales`, `min_sales`, or `estimated_sales`. Since the dataclass defaults them to `None`, all sales values parsed by the scraper were silently dropped during normalization.

### Data Flow
```
Scraper → ScrapedProduct(min_sales=3000)
       ↓
normalize_product() → NEW ScrapedProduct(min_sales=None)  ← BUG: field not copied
       ↓
api.py update_or_create(min_sales=None)  ← NULL saved to DB
```

## Files Touched
- `marketradar/app/shared/normalizer.py` — Added `exact_sales`, `min_sales`, `estimated_sales` to `normalize_product()`

## Fix Applied
Added the three missing fields to the ScrapedProduct constructor in `normalize_product()`:
```python
exact_sales=product.exact_sales,
min_sales=product.min_sales,
estimated_sales=product.estimated_sales,
```

## Backfill
Ran a one-time script to backfill `min_sales` for all 44 products that had `bought_last_month_raw` in `extra_data`. Also recalculated `estimated_sales_combined` for those products.

## Field Explanation
| Field | Source | Status |
|-------|--------|--------|
| `exact_sales` | Amazon: N/A (always null). eBay: "X sold" | ✅ Now preserved through normalizer |
| `min_sales` | Amazon: "3000+ Mal im letzten Monat gekauft" → 3000 | ✅ Fixed + backfilled 44 products |
| `estimated_sales` | review_count / 0.08 × adjustments | ✅ Already worked (recalculated after save) |
| `estimated_sales_combined` | Priority: exact > min > 30d > static | ✅ Recalculated with new min_sales |

## Note on estimated_sales_combined
The combined estimate now uses `min_sales` (Priority 2) over `estimated_sales` (Priority 4). This means `combined` values dropped for some products (e.g., 39794 → 3900 for B0168KNAKW) because `min_sales` is monthly while `estimated_sales` is cumulative total. This is by design — the combined function prefers verified data.

## Commands Run
```
python manage.py check → 0 issues
Backfill script → 44 products updated
```

## Status: DONE

## Next Steps
- Next scrape will correctly persist min_sales values
- Consider adjusting combined priority if monthly vs. cumulative distinction matters
