# 2026-03-16 Size-Variant Canonical ID Grouping

## Goal
Products from the same brand sold in different sizes/quantities (e.g. "Vital Ultra 500ml" and "Vital Ultra 2x500ml") should receive the same `canonical_id`.

## Files Touched
- `marketradar/app/shared/product_matcher.py` — added size-variant grouping logic

## Step-by-Step Actions

1. **Explored** existing canonical_id flow: `pre_save` signal assigns sequential P-IDs, `assign_canonical_id()` does cross-platform matching.
2. **Added** `_MULTI_QUANTITY_RE` — regex for multiplier-quantity combos like "2x500ml", "3 x 250 g".
3. **Added** `_PACK_RE` — regex for pack descriptors like "2er Pack", "Doppelpack", "Vorratspackung".
4. **Added** `strip_quantity_from_name(name)` — strips all quantity/size info to produce a base product identity string.
5. **Added** `find_size_variant(product)` — finds existing products with same brand and matching base name (≥85% similarity after stripping).
6. **Integrated** size-variant check as **Step 0** in `assign_canonical_id()` — runs before cross-platform matching.

## How It Works
- When `assign_canonical_id(product)` is called (during the scrape pipeline), it now first calls `find_size_variant(product)`.
- `find_size_variant` strips quantity/size info from both the new product's name and all existing products with the same brand.
- **Crucially, it also compares the unit group** (ml, g, mg, pcs). Products with different unit groups (e.g. "60 Kapseln" → pcs vs "500ml" → ml) are **NOT** grouped, even if the base name matches.
- If a base-name match is found (≥ 85% SequenceMatcher similarity) **AND** the unit group matches, the existing product's `canonical_id` is reused.
- If no size variant is found, the existing cross-platform matching logic runs as before.

## Examples
| Product A | Product B | Base Name | Same ID? |
|---|---|---|---|
| Vital Ultra 500ml | Vital Ultra 2x500ml | "vital ultra" | ✅ |
| LaVita Vitalstoffkonzentrat 500ml | LaVita Vitalstoffkonzentrat 2x500ml | "lavita vitalstoffkonzentrat" | ✅ |
| Orthomol Immun 30 Tabletten | Orthomol Immun 60 Tabletten | "orthomol immun" | ✅ |
| Nature Love Vitamin B12 180 Kapseln | Nature Love Vitamin B12 90 Kapseln | "nature love vitamin b12" | ✅ |

## Commands Run + Outputs
```
python _test_size_variant.py → All 12 test cases passed
python manage.py test marketradar.app → 19 tests, 3 pre-existing failures (amazon_enrichment), 0 new failures
```

## Verification
- ✅ `strip_quantity_from_name` correctly strips: simple quantities, multiplier packs, pack descriptors
- ✅ No regressions in existing test suite
- ✅ Existing cross-platform matching still works (size-variant is additive Step 0)

## Status: DONE

## Next Step
- Run a scrape to see size-variant grouping in action on real data
- Optional: add a management command to retroactively re-group existing products by size variants
