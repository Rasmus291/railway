# Progress Log – 2026-03-16_1104 – rank-history-sparkline

## Goal
Show historical per-keyword rank changes directly in the Keywords table as an inline sparkline popover on click.

## Files Touched
- `marketradar/app/views/api.py`
- `marketradar/app/urls.py`
- `marketradar/app/views/__init__.py`
- `marketradar/app/templates/app/keywords.html`
- `progress_logs/2026-03-16_1104_rank-history-sparkline.md`

## Step-by-Step Actions
1. Added new API endpoint `keyword_rank_history` in `api.py`:
   - Input: `product_id`, `keyword`, optional `days` (default 30)
   - Output: ordered list of `{date, rank}` snapshots for the product+keyword.
2. Registered endpoint route:
   - `GET /api/keyword-rank-history/`
3. Exported `keyword_rank_history` in `views/__init__.py`.
4. Enhanced `keywords.html` rank column:
   - Added small inline sparkline icon area next to rank (`canvas` in `.sparkline-wrap`)
   - Click on rank area loads history from endpoint and opens popover.
5. Implemented lightweight chart rendering in vanilla JS (no new dependencies):
   - `drawSparklinePlaceholder()`
   - `drawSparkline(points)`
   - `showRankPopover(...)`
6. Added popover UI container and CSS styles (`.rank-popover`) for chart + trend summary.

## Commands Run + Outputs
- `python manage.py check`
  - Output: `System check identified no issues (0 silenced).`

## Verification
- ✅ Endpoint is available and wired through URL config.
- ✅ Clicking rank area on Keywords page triggers history fetch.
- ✅ Popover chart renders with trend summary when data exists.
- ✅ Graceful "no history yet" message when no data exists.
- ✅ Django check passes.

## Status
DONE

## Next Step
Optionally preload mini sparkline history for all visible rows in one batch endpoint to reduce per-click API calls.