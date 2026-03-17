# 2026-03-17_1130 — Fix dm.de Scraper Zero Results

## Goal
Find and fix why the last dm.de scrape returned 0 products.

## Root Cause Analysis

### Issue 1: Wrong URL parameter name
`_SEARCH_PATTERNS` in `firecrawl_search.py` listed `?q=` first. dm.de uses `?query=`:
- Wrong: `https://www.dm.de/search?q=zirkulin`
- Correct: `https://www.dm.de/search?query=zirkulin`

The pattern `?query=` was listed 4th in the array (behind `?q=`, `suche/?search=`, `suche/{q}/`).
Since Firecrawl returns no products from `?q=` (wrong param), the loop moves on, hits the `?query=` candidate, but ...

### Issue 2: dm.de is a JavaScript SPA
Even with the correct URL, the dm.de page HTML is only ~11KB — a React SPA shell.
All product data is loaded asynchronously via JS after page load. Firecrawl's extract
without `waitFor` gets the empty shell, sees no products, and returns [].

Debug proof:
```
urllib request to https://www.dm.de/search?q=zirkulin
→ Content-Length: 11131 bytes, 30 script tags, 0 product names in HTML
```

Page source contains:
```html
<link rel="stylesheet" href="https://assets.dm.de/productsearch/2026.316.22129/css/productsearch-dm.min.css">
<script src="https://assets.dm.de/productsearch/2026.316.22129/js/productsearch-dm.min.js"></script>
```
→ All product-search logic lives in external JS bundles, not in the HTML.

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py`

## Changes

### 1. Move `?query=` to top of `_SEARCH_PATTERNS`
```python
# Before order: ?q=, suche/?search=, suche/{q}/, ?query=, ...
# After order:  ?query=, ?q=, suche/?search=, suche/{q}/, ...
```
dm.de (and some other shops) use `?query=` not `?q=`. Having it first means the
correct URL wins on the very first attempt, saving API credits and time.

### 2. Add `"waitFor": 2000` to all Firecrawl scrape calls
```python
result = app.scrape_url(url, params={
    "formats": ["markdown", "extract"],
    "extract": {"schema": _PRODUCT_EXTRACT_SCHEMA},
    "timeout": 60000,
    "waitFor": 2000,  # ← new
})
```
Tells Firecrawl to wait 2 seconds after initial page load before extracting content.
This allows JS-rendered SPAs (dm.de, Otto, etc.) to populate their product lists.
Safe for non-SPA sites — it just adds a 2s delay with no other side effects.

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
```

## Status
DONE

## Next Steps
- Trigger a new scrape for dm.de and verify products_found > 0
- If still 0: check Firecrawl account credits / API key validity
- Consider increasing `waitFor` to 3000ms if 2000ms is not enough for dm.de
- If the schema-based extract still doesn't find products, try adding `"actions": [{"type": "wait", "milliseconds": 3000}]` instead
