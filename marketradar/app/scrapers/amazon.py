from __future__ import annotations

import logging

from .dataclasses import ScrapedProduct
from .serpapi_base import SerpApiBaseScraper
from .registry import registry

logger = logging.getLogger(__name__)


class AmazonScraper(SerpApiBaseScraper):
    SCRAPER_KEY = "amazon_de"
    SCRAPER_NAME = "Amazon DE"
    ENGINE = "amazon"

    def scrape(self, query: str, enrich_details: bool = False) -> list[ScrapedProduct]:
        items = self._search_all_pages(
            {"k": query, "amazon_domain": "amazon.de"},
            results_key="organic_results",
        )
        results: list[ScrapedProduct] = []

        for item in items:
            results.append(
                ScrapedProduct(
                    external_id=item.get("asin", ""),
                    name=item.get("title", ""),
                    url=item.get("link", ""),
                    seller_name=item.get("seller", "") or item.get("brand", ""),
                    price=_parse_price(
                        item.get("extracted_price", item.get("price"))
                    ),
                    currency="EUR",
                    rating=_safe_float(item.get("rating")),
                    review_count=_safe_int(item.get("reviews")),
                    category="",
                    rank=_safe_int(item.get("position")),
                    rank_category=_extract_bsr_category(item),
                    exact_sales=None,
                    min_sales=_parse_bought_last_month(item.get("bought_last_month", "")),
                    extra_data={
                        "is_prime": item.get("is_prime", False),
                        "thumbnail": item.get("thumbnail", ""),
                        "bought_last_month_raw": item.get("bought_last_month", ""),
                        "bsr": item.get("best_sellers_rank", item.get("global_rating", "")),
                    },
                    raw_item=item,
                )
            )

        if enrich_details:
            self._enrich_seller_brand(results)

        return results

    # ------------------------------------------------------------------
    # Product-detail enrichment (amazon_product engine)
    # ------------------------------------------------------------------

    def _enrich_seller_brand(self, products: list[ScrapedProduct]) -> None:
        """Enrich products missing seller/brand via SerpApi amazon_product engine.

        Minimises API credit usage by:
        1. Skipping products that already have a seller_name from the search.
        2. Checking DB for previously-enriched ASINs (cross-scrape cache).
        3. Calling the product-detail API only for truly unknown ASINs.
        """
        needs = [p for p in products if not p.seller_name and p.external_id]
        if not needs:
            logger.info("All products already have seller_name — skipping enrichment.")
            return

        asins = [p.external_id for p in needs]
        cached = self._load_cached_sellers(asins)

        remaining: list[ScrapedProduct] = []
        for p in needs:
            if p.external_id in cached:
                p.seller_name = cached[p.external_id]
                logger.debug("Cache hit for ASIN %s → %s", p.external_id, p.seller_name)
            else:
                remaining.append(p)

        logger.info(
            "Enrichment: %d products need detail, %d from cache, %d API calls required.",
            len(needs), len(needs) - len(remaining), len(remaining),
        )

        for p in remaining:
            detail = self._fetch_product_detail(p.external_id)
            if detail:
                seller = detail.get("seller", "")
                brand = detail.get("brand", "")
                p.seller_name = seller or brand
                p.extra_data["brand_from_detail"] = brand
                p.extra_data["seller_from_detail"] = seller
                logger.debug(
                    "Enriched ASIN %s → seller=%r, brand=%r",
                    p.external_id, seller, brand,
                )

    def _load_cached_sellers(self, asins: list[str]) -> dict[str, str]:
        """Return {asin: seller_name} for ASINs already stored in the DB."""
        try:
            from marketradar.app.models import Product, Platform

            platform = Platform.objects.filter(scraper_key=self.SCRAPER_KEY).first()
            if not platform:
                return {}
            rows = (
                Product.objects
                .filter(platform=platform, external_id__in=asins)
                .exclude(seller_name="")
                .values_list("external_id", "seller_name")
            )
            return dict(rows)
        except Exception:
            logger.debug("Could not load cached sellers — continuing without cache.")
            return {}

    def _fetch_product_detail(self, asin: str) -> dict | None:
        """Fetch brand/seller for a single ASIN via SerpApi amazon_product engine.

        Returns ``{"brand": ..., "seller": ...}`` or *None* on failure.
        Uses 1 SerpApi credit.
        """
        try:
            raw = self._search({
                "engine": "amazon_product",
                "asin": asin,
                "amazon_domain": "amazon.de",
            })
            product_info = raw.get("product_information", {})
            brand = (
                product_info.get("brand", "")
                or raw.get("product_results", {}).get("brand", "")
            )
            # Seller may live in buybox or buybox_winner
            buybox = raw.get("buybox_winner", raw.get("buybox", {}))
            seller = ""
            if isinstance(buybox, dict):
                seller_obj = buybox.get("seller", buybox)
                if isinstance(seller_obj, dict):
                    seller = seller_obj.get("name", "")
                elif isinstance(seller_obj, str):
                    seller = seller_obj
            return {"brand": brand, "seller": seller}
        except Exception as exc:
            logger.warning("Detail fetch failed for ASIN %s: %s", asin, exc)
            return None


def _parse_price(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = str(value).replace("\u20ac", "").replace(",", ".").strip()
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        return None


def _safe_float(value) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _safe_int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _extract_bsr_category(item: dict) -> str:
    """Extract BSR category from Amazon item data."""
    bsr = item.get("best_sellers_rank")
    if isinstance(bsr, list) and bsr:
        return bsr[0].get("category", "")
    if isinstance(bsr, dict):
        return bsr.get("category", "")
    return ""


def _parse_bought_last_month(value) -> int | None:
    """Parse Amazon 'bought_last_month' string like '1K+ bought in past month' to int."""
    if not value:
        return None
    text = str(value).lower().replace(",", "").replace(".", "").strip()
    import re
    match = re.search(r"(\d+)\s*k\+?", text)
    if match:
        return int(match.group(1)) * 1000
    match = re.search(r"(\d+)", text)
    if match:
        return int(match.group(1))
    return None


# Self-register
registry.register(AmazonScraper.SCRAPER_KEY, AmazonScraper)
