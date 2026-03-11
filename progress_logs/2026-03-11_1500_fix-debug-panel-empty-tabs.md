# Fix Debug Panel Empty Tabs (Competitor→Platform JS mismatch)

**Goal:** Diagnose and fix why all Debug Panel tabs except API-Felder were empty.

## Root Cause

The `Competitor` model was renamed to `Platform` and the Python API was updated,
but the frontend JavaScript in `debug_panel.html` still referenced the old
`competitor`-based key names. This caused `renderOverview()` to crash on
`data.competitors.length` (undefined), which killed the entire `.then()` chain
and prevented **all** JS-rendered tabs from populating.

The **API-Felder** tab was unaffected because it's server-side rendered via
Django templates and doesn't depend on the fetch.

An additional bug: the `.catch()` handler wrote to an already-hidden spinner
element, so the error was invisible to the user.

## Files touched

| File | Action |
|------|--------|
| `templates/app/debug_panel.html` | Fixed 4 naming mismatches + catch handler + UI labels |

## Mismatches fixed

| JS expected (old) | API returns (correct) | Location |
|---|---|---|
| `data.competitors` | `data.platforms` | `renderOverview()`, `renderCompetitors()` |
| `s.active_competitors` | `s.active_platforms` | `renderScrapers()` |
| `data.data_overview.products_by_competitor` | `data.data_overview.products_by_platform` | `renderDataFields()` |
| `s.competitor__name` | `s.platform__name` | `renderRecentScrapes()` |

## Additional fixes

- `.catch()` handler now shows the spinner before writing the error message
- All UI labels updated: "Competitors" → "Platforms" (tab button, headings, table headers, empty-state text)

## Commands run + outputs

```
python manage.py check --no-color
→ System check identified no issues (0 silenced).

python -c "...debug_panel_api smoke test..."
→ Top keys: scrapers, pipeline, data_overview, recent_scrapes, data_sample,
  scraped_product_fields, config, platforms
→ All JS key references now match API response keys.
```

## Verification

- [x] `manage.py check` passes
- [x] API returns `platforms`, `active_platforms`, `products_by_platform`, `platform__name`
- [x] JS now references the same keys
- [x] `.catch()` handler makes error visible

## Status: DONE

## Next steps

- `git add -A; git commit -m "fix: align debug panel JS with Platform rename (was Competitor)"`
- Load debug panel in browser to visually confirm all tabs populate
