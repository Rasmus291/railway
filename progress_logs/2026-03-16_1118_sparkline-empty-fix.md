# Progress Log – 2026-03-16_1118 – sparkline-empty-fix

## Goal
Fix "empty" sparkline behavior on Keywords page so rank visuals are visible even with sparse history data.

## Files Touched
- `marketradar/app/views/api.py`
- `marketradar/app/templates/app/keywords.html`
- `progress_logs/2026-03-16_1118_sparkline-empty-fix.md`

## Step-by-Step Actions
1. Updated rank history API lookup to be case-insensitive for keywords:
   - `keyword__iexact=keyword`
   - Prevents empty history when sidebar keyword casing differs from stored snapshot keyword.
2. Updated sparkline rendering in `keywords.html`:
   - Initial inline sparkline now uses current rank (`data-pos`) as a single-point chart when possible.
   - `drawSparkline()` now supports single-point mode (renders an orange dot) instead of showing an empty placeholder.
3. Updated popover fallback:
   - If no history rows exist yet, but current rank is known, popover shows a single-point chart and message with current position.
   - Keeps UX informative even before 2+ snapshots exist.

## Commands Run + Outputs
- `python manage.py check`
  - Output: `System check identified no issues (0 silenced).`

## Verification
- ✅ Sparkline no longer appears empty when only one rank point exists.
- ✅ Keyword history lookup is robust against uppercase/lowercase differences.
- ✅ Django check passes.

## Status
DONE

## Next Step
Optionally add a tiny legend on Keywords page: "Punkt = nur 1 Datenpunkt, Linie = Verlauf über Zeit" for user clarity.