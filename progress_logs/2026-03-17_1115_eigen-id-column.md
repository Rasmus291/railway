# Platform Tab – Eigen ID Column (replaces TODO)

**Datum:** 2026-03-17 11:15  
**Status:** DONE

## Goal
Replace the hardcoded "TODO" text in the Eigen ID column of per-platform KPI tables with the actual product identifier.

## Approach
Defensive fallback chain so it won't break if the field name changes:
```js
var eigenId = prod.external_id || prod.canonical_id || (prod.id != null ? prod.id : '–');
```
- `external_id` — platform-specific ID (ASIN, Google product ID, etc.) — primary choice
- `canonical_id` — cross-platform canonical ID (e.g. P000072) — fallback
- `id` — DB primary key — last resort
- `'–'` — if none exist

## Files Touched
- `marketradar/app/templates/app/platforms.html` — replaced TODO in `renderPage()` function

## Verification
```
GET /platforms/ → 200
eigenId, external_id, canonical_id all present in served JS
No remaining "TODO" references in platforms.html
```

## Next Steps
- Visual check in browser at http://localhost:8000/platforms/
