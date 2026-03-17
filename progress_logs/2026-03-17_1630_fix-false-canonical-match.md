# 2026-03-17_1630 — Fix false canonical_id match (Rotbäckchen Immun vs Vitaminformel)

## Problem
"Rotbäckchen Vital Vitaminformel 3 x 450ml" (DocMorris, ID 54) and
"ROTBÄCKCHEN Vital Immun Formel 3er Pack (3 x 450 ml)" (Amazon DE, ID 29)
were incorrectly grouped under the same canonical_id **P000029**.

These are **two different products** (different formulas), NOT size variants.

## Root Cause

### Why the false match happened (cross-platform matching):
1. `_score_name()` uses `distinctive_word_overlap()` to boost the name similarity score.
2. Both products had only `"ROTBÄCKCHEN"` as a distinctive word → `dw_overlap = 1.0`.
3. `ratio = max(ratio, dw_overlap)` → name score inflated to **1.0** (even though the real core name similarity is only 0.885).
4. Combined with same brand (+qty match) the total score was **0.775**, well above the old `auto_match` threshold of **0.46**.

### Why it wasn't caught by size-variant logic:
`find_size_variant()` has threshold 0.93 and correctly did NOT match them (core_ratio 0.885 < 0.93). The false match came from the CROSS-PLATFORM matching path.

## Fixes

### Fix 1 — Guard the `dw_overlap` boost in `_score_name()`
**File**: `marketradar/app/shared/product_matcher.py`

Before: `ratio = max(ratio, dw_overlap)` (unconditional boost)
After: Only apply dw_overlap boost when `core_sim >= 0.93`
(i.e., when base names are already nearly identical after stripping quantities)

This prevents the brand-only overlap from inflating scores for different-formula
products that share only the brand name as distinctive word.

### Fix 2 — Raise `SCORE_THRESHOLDS["auto_match"]` from 0.46 → 0.75
**File**: `marketradar/app/shared/product_matcher.py`

The old threshold of 0.46 was far too permissive. A threshold of 0.75 requires
stronger evidence of identity before auto-linking products.

### Fix 3 — Unlink wrongly merged DB entry
Product 54 ("Rotbäckchen Vital Vitaminformel") was reassigned from P000029 → **P000064**.
`Product.objects.filter(id=54).update(canonical_id='P000064')`

## Verification

```
New score after fix: 0.7291   <  threshold 0.75  →  no match ✓
p29: P000029 | ROTBÄCKCHEN Vital Immun Formel 3er Pack...
p54: P000064 | Rotbäckchen Vital Vitaminformel 3 x 450ml
```

## Files Touched
- `marketradar/app/shared/product_matcher.py` — 2 changes

## Status: DONE

## Note on existing cross-platform groups
After this fix, the only remaining cross-platform groups are:
- P000013: Rabenhorst Rotbäckchen Immunstark Bio (DocMorris) ↔ ROTBÄCKCHEN Immunstark 6er Pack (Amazon)
- P000050: Sanostol Probierpackung 30ml (DocMorris) ↔ Sanostol Multi-Vitamine (Amazon)
These should be validated manually. The new threshold prevents future false positives.

## Next Steps
- Run `python manage.py reassign_canonical_ids --dry-run` after next scrape to
  verify grouping looks correct
- If a product is wrongly matched in the future:
  1. Find its `canonical_id` in the explorer
  2. Run: `python manage.py shell -c "from app.models import Product;
     from app.shared.product_matcher import _next_p_id;
     Product.objects.filter(id=<ID>).update(canonical_id=_next_p_id())"`
