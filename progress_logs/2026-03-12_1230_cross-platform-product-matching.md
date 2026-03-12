# Cross-Platform Product Matching (canonical_id)

**Date:** 2026-03-12 12:30  
**Goal:** Assign a shared `canonical_id` to the same product across different platforms using weighted multi-signal matching.

## Files touched
- `marketradar/app/shared/product_matcher.py` — **NEU** — complete matching module with quantity extraction, signal scoring, and canonical ID assignment
- `marketradar/app/views/api.py` — import + call `assign_canonical_id()` in all 3 scrape views

## Matching logic
Weighted score from 5 signals:
1. Name similarity (40%) — SequenceMatcher, min 60% threshold
2. Brand/seller (25%) — exact match (case-insensitive)
3. Price proximity (15%) — ±15% tolerance, linear decay
4. Quantity (15%) — extracted from name (e.g. "500ml", "120 Kapseln")
5. Category (5%) — same product category

Score ≥ 0.75 → auto-match → share canonical_id  
Score < 0.75 → new UUID  

## Verification
```
Quantity extraction:
  "500ml" → (500.0, "ml") ✅
  "120 Kapseln" → (120.0, "pcs") ✅
  "1.5 kg" → (1500.0, "g") ✅

Matching scores:
  Similar (LaVita 500ml vs Lavita 500ml different name) → 0.89 ✅ (auto-match)
  Different (LaVita vs Doppelherz) → 0.0 ✅ (no match)

Imports: all 3 views import OK ✅
Django check: no issues ✅
```

## Status: DONE

## Next steps
- Run scraping on multiple platforms to see canonical_id assignment in action
- Consider admin UI to manually link/unlink products
- Consider a management command to retroactively match existing products
