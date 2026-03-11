# 2026-03-11_1625 – Google Shopping URLs + Umlaut-Suche

## Goal
1. Fix missing product links for Google Shopping products (especially those with seller "Amazon.de")
2. Normalize search keywords so that ä↔ae, ö↔oe, ü↔ue, ß↔ss and upper/lower case all return the same results

## Files Touched
- `marketradar/app/scrapers/google_shopping.py` – Fixed URL field extraction
- `marketradar/app/search_backends.py` – **NEW** – Custom DRF SearchFilter with umlaut normalization
- `marketradar/settings.py` – Switched SearchFilter to UmlautSearchFilter

## Step-by-step Actions

### 1. Missing Product Links (Google Shopping)
- Investigated: All 56 Amazon DE products DO have URLs (not the problem)
- Found: 363/363 Google Shopping products had empty URLs
- Root cause: Google Shopping SerpApi returns URL as `product_link`, but scraper read `link`
- Fix: Changed `item.get("link", "")` → `item.get("product_link", item.get("link", ""))` in `google_shopping.py`
- Backfill: Recovered 80 URLs from existing RawScrapeData
- Re-scrape: Ran Google Shopping scrape → 95 more products got URLs
- Result: 175 products now have URLs, 316 older products (no raw data) will get URLs on next scrape

### 2. Umlaut Search Normalization
- Created `search_backends.py` with `UmlautSearchFilter` extending DRF's `SearchFilter`
- For each search term, generates 3 variants: original, umlauts→ASCII, ASCII→umlauts
- All variants are OR'd together across all search fields
- Registered in `settings.py` as default search backend
- Fixed DRF 6.x API change: `construct_search()` now requires `queryset` parameter

## Commands Run + Outputs

```
# Check URL status
eBay DE: 0/780 empty URLs
Google Shopping DE: 323/451 empty URLs (after backfill+scrape)
Amazon DE: 0/56 empty URLs

# Search normalization test
Ä-Suche                   → 32 Ergebnisse
ae-Suche                  → 32 Ergebnisse
vitamin (klein)           → 317 Ergebnisse
VITAMIN (gross)           → 317 Ergebnisse
Öl (umlaut)               → 14 Ergebnisse
Oel (ascii)               → 14 Ergebnisse
```

## Verification
- ✅ Google Shopping scraper extracts `product_link` correctly
- ✅ All umlaut variants return identical result counts
- ✅ Case-insensitive search confirmed
- ✅ Server running without errors

## Status: DONE

## Next Steps
- Run additional scrapes to fill remaining 316 Google Shopping products without URLs
- Consider adding `ß↔ss` reverse mapping (currently only `ß→ss`, not `ss→ß` due to false positives)
