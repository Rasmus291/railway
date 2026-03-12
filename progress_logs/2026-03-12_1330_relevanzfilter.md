# Progress Log – 2026-03-12_1330 – Relevanzfilter & SQLite-Fix

## Goal
1. Fix SQLite JSON `__contains` error on search-variants and search_exact endpoints
2. Add ads support to Google Shopping scraper
3. Create product relevance filter for LaVita competitive analysis

## Files Touched
- `marketradar/app/views/viewsets.py` – SQLite JSON fix + relevance filter in `get_queryset`
- `marketradar/app/search_backends.py` – SQLite JSON fix for `search_exact`
- `marketradar/app/scrapers/serpapi_base.py` – `extra_results_keys` parameter for ads
- `marketradar/app/scrapers/google_shopping.py` – Ads integration + dedup
- `marketradar/app/templates/app/products.html` – AD badge + relevance dropdown + IRRELEVANT badge
- `marketradar/app/serializers/product.py` – `relevance` field added
- `marketradar/app/relevance.py` – NEW: Keyword-based relevance scoring module

## Step-by-Step Actions

### 1. SQLite JSON Fix
- Replaced `extra_data__found_via_queries__contains=variant` with `RawSQL` + `json_each()` in viewsets.py and search_backends.py
- SQLite doesn't support Django's `__contains` on JSONField arrays
- Used: `pk__in=RawSQL("SELECT id FROM app_product WHERE EXISTS (SELECT 1 FROM json_each(extra_data, '$.found_via_queries') WHERE value = %s)", [variant])`

### 2. Ads Support
- Modified `_search_all_pages` in serpapi_base.py to accept `extra_results_keys` parameter
- GoogleShoppingScraper now passes `extra_results_keys=["ads"]`
- Ad items tagged with `_is_ad=True`, `_source_key="ads"` in extra_data
- Products deduped by `external_id` to avoid duplicates between ads and organic
- AD badge (orange) added to UI
- **Finding:** SerpApi returns NO sponsored flags for Google Shopping engine

### 3. Relevance Filter
- Created `relevance.py` with keyword-based scoring
- Positive keywords: supplement, vitamin, mineral, mikronährstoff, etc. (+1 each)
- Negative keywords: wc, toilette, bürostuhl, couchtisch, etc. (-2 each)
- Labels: relevant (score > 0), neutral (0), irrelevant (< 0)
- Filter via `?relevance=relevant|neutral|irrelevant|not_irrelevant`
- UI dropdown: "Ohne Quatsch" (default, excludes irrelevant), "Nur Relevante", etc.
- IRRELEVANT badge (grey) shown on products in table

## Verification
```
search=lavita (all):         53 products
search=lavita (not_irrelevant): 27 products (toilets, furniture removed)
search=lavita (relevant):    15 products (supplements only)
search=lavita (irrelevant):  26 products (WC, chairs, etc.)
```

search-variants endpoint: 200 OK, returns correct counts
search_exact filter: 200 OK, returns correct filtered products

## Status: DONE

## Next Steps
- `git pull` to get origin/main commit
- `git add . && git commit -m "Relevanzfilter, SQLite-Fix, Ads-Support"`
- `git push`
- Consider storing relevance_score in DB for better performance at scale
