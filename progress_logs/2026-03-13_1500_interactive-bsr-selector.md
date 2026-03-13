# Interactive BSR Category Selector

**Date:** 2026-03-13 15:00  
**Goal:** Make BSR categories interactively selectable per product — selecting a category shows its BSR rank prominently.

## Files Touched
- `marketradar/app/templates/app/products.html` — Redesigned `buildBsrCell()` + added change handler
- `marketradar/app/templates/app/platforms.html` — Redesigned `buildBsrCellPlatform()` + added change handler

## Changes Made

### New Design (both pages)
1. **Prominent rank display**: BSR rank shown as bold `#187` above the dropdown
2. **Category-only dropdown**: `<select>` shows only category names (no rank in options)
3. **Interactive update**: Selecting a different category instantly updates the rank number via `data-rank` attribute on `<option>`
4. **Single category**: Shows rank prominently with category name below in small text
5. **Event delegation**: `change` listener on parent container catches `.bsr-cat-select` changes

### Technical Details
- Each BSR cell gets a unique `id` (`bsr-{product_id}` / `bsr-plat-{product_id}`)
- `<option data-rank="187">` stores raw rank; JS reads it on change and formats with `toLocaleString('de-DE')`
- XSS protection via `esc()` preserved
- Fallback to search position unchanged

## Commands Run
```
python manage.py check  →  System check identified no issues (0 silenced).
```

## Verification
- Django system checks pass
- No model/migration changes needed (purely frontend)

## Status: DONE

## Next Steps
- Reload the products page in browser to verify BSR dropdowns
- Test with products that have multiple BSR categories
