# Combined Sales Estimation

**Date:** 2026-03-12 12:00  
**Goal:** Add `estimated_sales_combined` — a single intelligent estimate that combines all available sales data sources with a confidence hierarchy.

## Files touched
- `marketradar/app/shared/sales_estimator.py` — added `estimate_sales_combined()` function with detailed comments
- `marketradar/app/models/products.py` — added `estimated_sales_combined` field
- `marketradar/app/migrations/0008_estimated_sales_combined.py` — new migration
- `marketradar/app/views/api.py` — import + call `estimate_sales_combined()` in all 3 scrape views
- `marketradar/app/serializers/product.py` — added `estimated_sales_combined` to fields

## Confidence hierarchy (implemented)
1. `exact_sales` — 100% trusted (directly from platform)
2. `min_sales` — floor + max(floor, 30d) or floor × 1.3 uplift
3. `estimated_sales_30d` — medium confidence, adjusted by rating plausibility
4. `estimated_sales` — lowest confidence fallback (2-snapshot delta or static)

## Verification (all test cases pass)
```
exact_sales=500 → 500 (direct)
min=1000, 30d=800 → 1000 (max of floor and 30d)
min=1000, 30d=1500 → 1500 (30d is above floor)
min=1000 only → 1300 (1000 × 1.3 uplift)
30d=500, rating=4.2 → 485 (500 × 0.97 rating adj.)
est=1200 only → 1200 (fallback)
nothing → None
Django check: no issues
```

## Status: DONE

## Product sales fields summary (6 total)
| Field | Source | Type |
|-------|--------|------|
| `exact_sales` | Scraped directly (eBay "X sold") | Hard data |
| `min_sales` | Scraped minimum (Amazon "1K+ bought") | Hard data |
| `estimated_sales` | 2-snapshot delta or static review/0.08 | Estimate |
| `estimated_sales_30d` | 30-day rolling review delta | Estimate |
| `estimated_sales_combined` | Best of all above per hierarchy | Combined |

## Next steps
- Add `estimated_sales_combined` to HTML product tables
- Consider adding a tooltip/explanation field showing which source was used
