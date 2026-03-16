# 2026-03-16 eBay Multi-Page Scraping

## Goal
Enable eBay scraper to fetch all pages of search results (like Amazon already does), instead of only the first page.

## Files Touched
- `marketradar/app/scrapers/ebay.py` — switched from `_search()` to `_search_all_pages()`

## Step-by-Step Actions
1. Reviewed Amazon scraper — uses `_search_all_pages()` from `SerpApiBaseScraper`
2. Reviewed eBay scraper — was using `_search()` (single page only)
3. Changed `EbayScraper.scrape()` to use `self._search_all_pages(params, results_key="organic_results")`
4. Verified import and method availability

## Change (1 line change)
```python
# BEFORE:
raw = self._search({"_nkw": query, "ebay_domain": "ebay.de"})
for item in raw.get("organic_results", []):

# AFTER:
items = self._search_all_pages(
    {"_nkw": query, "ebay_domain": "ebay.de"},
    results_key="organic_results",
)
for item in items:
```

## Pagination Behaviour
- Default: up to 10 pages (configurable via `SCRAPER_MAX_PAGES` setting)
- Hard max: 50 pages (configurable via `SCRAPER_HARD_MAX_PAGES`)
- `page_limit` parameter in API request controls per-request limit
- `page_limit: "all"` fetches up to the hard max

## Verification
- ✅ Import works
- ✅ `_search_all_pages` and `set_max_pages` available on EbayScraper
- ✅ Default max pages = 10

## Status: DONE

## Next Step
- Test with a live eBay scrape to verify pagination works with SerpApi's eBay engine
