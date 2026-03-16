# Progress Log – 2026-03-16_1200 – remove-demo-and-scrapebar

## Goal
Remove the demo scraper and hide the "Scrape-Ergebnisse" navigation bar entry, then verify system integrity.

## Files Touched
- `marketradar/app/templates/app/base.html`
- `marketradar/app/scrapers/demo.py` (deleted)
- `progress_logs/2026-03-16_1200_remove-demo-and-scrapebar.md` (new)

## Step-by-Step Actions
1. Removed the sidebar link to `page-scrape-results` from `base.html` to hide the scrape-results bar entry in the UI.
2. Deleted `app/scrapers/demo.py` to fully remove `DemoScraper` from auto-discovery.
3. Ran Django system checks.
4. Queried scraper registry keys to confirm `demo` is no longer registered.

## Commands Run + Outputs
1. `python manage.py check`
   - Output: `System check identified no issues (0 silenced).`
2. `python -c "from marketradar.app.scrapers.registry import registry; print(sorted(registry.list_all().keys()))"`
   - Output: `['amazon_de', 'ebay_de', 'firecrawl_site', 'google_search_products', 'google_shopping']`
   - `demo` is absent ✅
3. `Get-Date -Format "yyyy-MM-dd_HHmm"`
   - Output: `2026-03-16_1200`

## Verification
- ✅ Demo scraper removed from code and registry.
- ✅ Scrape-results sidebar entry hidden from UI navigation.
- ✅ Project checks pass.

## Status
DONE

## Next Step
Optional cleanup pass:
- remove/retire the `scrape_results` page route if it is no longer needed,
- keep API endpoints but move old/low-priority pages behind a debug/admin section,
- centralize keywords into one shared config source for UI + scraping logic.
