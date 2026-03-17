# Scrape Page – Live Credit Cost Estimate

**Datum:** 2026-03-17 12:00  
**Status:** DONE

## Goal
Show estimated SerpApi credit usage on the Scrape page based on selected options.

## Files Touched
- `marketradar/app/templates/app/scrape.html` — added credit estimate span + JS logic

## How It Works
Updates live as the user changes platform, page limit, or enrichment checkbox:

- **SerpApi scrapers** (amazon_de, ebay_de, google_shopping, google_search_products, firecrawl_site): `pages` credits for search
- **Amazon + Enrichment**: adds ~15-50 credits per page (1 per product detail call)
- **Non-SerpApi scrapers** (firecrawl_search, otto_de, rewe_de, shop_apotheke): shows "0 SerpApi-Credits"
- Color coding: green (<10), orange (10-50), red (>50)

## Examples
| Platform | Pages | Enrichment | Estimate |
|----------|-------|-----------|----------|
| Amazon DE | 5 | ✓ | ~80–255 Credits |
| Amazon DE | 5 | ✗ | ~5 Credits |
| Google Shopping | 3 | ✗ | ~3 Credits |
| Otto DE | 5 | ✗ | 0 Credits |

## Verification
```
GET /scrape/ → credit-estimate, updateCreditEstimate, serpApiKeys, SerpApi-Credits all FOUND
```
