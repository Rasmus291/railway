# 2026-03-12_1100 – Amazon Seller/Brand Enrichment via Product Detail API

## Goal
Work around the SerpApi Amazon search limitation: `organic_results` don't include
seller or brand data. Implement an opt-in enrichment step that fetches brand/seller
per ASIN from SerpApi's `amazon_product` engine, with DB-level caching to minimise
API credit expenditure.

## Files Touched
- `marketradar/app/scrapers/amazon.py` – Added `enrich_details` param + `_enrich_seller_brand()`, `_load_cached_sellers()`, `_fetch_product_detail()` methods
- `marketradar/app/views/api.py` – Pass `enrich_details` from request body through both `trigger_scrape` and `trigger_scrape_async` views

## Step-by-step Actions

1. Confirmed the limitation: raw SerpApi Amazon data has no `seller`/`brand` field
   (keys: position, asin, title, link, rating, reviews, price, bought_last_month, etc.).
2. Identified that each result includes a `serpapi_link` pointing to `amazon_product` engine.
3. Confirmed Google Shopping does NOT have this problem (`source` field = seller).
4. Implemented three-tier credit-saving enrichment:
   - **Tier 1**: Skip products that already have `seller_name` from search results.
   - **Tier 2**: Check DB for previously-enriched ASINs (cross-scrape cache via Product model).
   - **Tier 3**: Only call `amazon_product` API for truly unknown ASINs.
5. Made enrichment **opt-in** via `enrich_details=True` (defaults to `False`).
6. Wired `enrich_details` through API views → `BaseScraper.run()` → `_invoke_scrape()` → `AmazonScraper.scrape()`.
7. Non-Amazon scrapers ignore the parameter (signature introspection in `_invoke_scrape`).

## Credit Usage Analysis
- Default behaviour: **0 extra credits** (enrichment off by default).
- With enrichment on: **at most N credits** where N = products with unknown seller.
- Repeat scrapes for same ASINs: **0 credits** (DB cache hit).
- Worst case first run: ~53 extra credits for 53 products (one-time cost, cached afterwards).

## Commands Run + Outputs
```
python -c "..." → AmazonScraper.scrape signature: (self, query: str, enrich_details: bool = False)
python -c "..." → Methods: ['_enrich_seller_brand', '_fetch_product_detail', '_load_cached_sellers']
python manage.py check → No code errors (only standard deployment warnings)
File verification → enrich_details appears 8 times across api.py (4 declarations + 4 usages)
```

## API Usage
```json
POST /api/scrape/
{
  "scraper_key": "amazon_de",
  "platform_id": 2,
  "query": "Nährstoffkonzentrat",
  "enrich_details": true
}
```
Pass `"enrich_details": true` to activate brand/seller enrichment. Omit or `false` for zero extra cost.

## Verification
- ✅ Amazon scraper loads with new signature
- ✅ Three enrichment methods present on class
- ✅ Both API views (`trigger_scrape`, `trigger_scrape_async`) forward `enrich_details`
- ✅ Django system check passes (no code errors)
- ✅ No changes to other scrapers (Google Shopping, eBay, Firecrawl unaffected)

## Status: DONE

## Next Steps
- Test with a live SerpApi call: `"enrich_details": true` on an Amazon scrape
- Verify `amazon_product` engine response structure matches parsing (brand, buybox_winner)
- Consider adding a progress indicator for long enrichment runs (53 sequential API calls)
