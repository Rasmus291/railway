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

    def scrape(
        self,
        query: str,
        enrich_details: bool = False,
        enrich_descriptions: bool = False,
    ) -> list[ScrapedProduct]:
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
                        "bsr_categories": _extract_bsr_list(item.get("best_sellers_rank")),
                        "description": item.get("snippet", item.get("description", "")),
                    },
                    raw_item=item,
                )
            )

        # Optional description enrichment (cache first, then amazon_product detail API).
        if enrich_descriptions:
            self._enrich_missing_descriptions(results)

        if enrich_details:
            self._enrich_seller_brand(results)

        return results

    def _enrich_missing_descriptions(self, products: list[ScrapedProduct]) -> None:
        """Ensure Amazon products have a useful description for scoring/search.

        This runs on every scrape. It first reuses already stored DB descriptions and
        only calls the detail API for truly missing ASINs.
        """
        needs = [
            p for p in products
            if p.external_id and not str((p.extra_data or {}).get("description", "")).strip()
        ]
        if not needs:
            return

        cached_desc = self._load_cached_descriptions([p.external_id for p in needs])
        remaining: list[ScrapedProduct] = []
        for p in needs:
            desc = str(cached_desc.get(p.external_id, "")).strip()
            if desc:
                p.extra_data["description"] = desc
            else:
                remaining.append(p)

        for p in remaining:
            detail = self._fetch_product_detail(p.external_id, credit_type="Beschreibung")
            if detail and detail.get("description"):
                p.extra_data["description"] = detail["description"]

    # ------------------------------------------------------------------
    # Product-detail enrichment (amazon_product engine)
    # ------------------------------------------------------------------

    def _enrich_seller_brand(self, products: list[ScrapedProduct]) -> None:
        """Enrich products via SerpApi amazon_product engine.

        Fetches seller/brand and BSR categories for products that are
        missing either.  Minimises API credit usage by:
        1. Checking DB for previously-enriched ASINs (cross-scrape cache).
        2. Calling the product-detail API only for truly unknown ASINs.
        """
        needs = [
            p for p in products
            if p.external_id and (
                not p.seller_name
                or not p.extra_data.get("bsr_categories")
                or not p.extra_data.get("description")
            )
        ]
        if not needs:
            logger.info("All products already enriched — skipping.")
            return

        # Cache covers seller_name only; BSR still requires an API call
        asins = [p.external_id for p in needs]
        cached = self._load_cached_sellers(asins)

        remaining: list[ScrapedProduct] = []
        for p in needs:
            if p.external_id in cached and not p.seller_name:
                p.seller_name = cached[p.external_id]
                logger.debug("Cache hit for ASIN %s → %s", p.external_id, p.seller_name)
            # Still need API call if any required detail is missing
            if (
                not p.extra_data.get("bsr_categories")
                or not p.seller_name
                or not str((p.extra_data or {}).get("description", "")).strip()
            ):
                remaining.append(p)

        logger.info(
            "Enrichment: %d products need detail, %d from cache, %d API calls required.",
            len(needs), len(needs) - len(remaining), len(remaining),
        )

        for p in remaining:
            detail = self._fetch_product_detail(p.external_id, credit_type="Enrichment")
            if detail:
                seller = detail.get("seller", "")
                brand = detail.get("brand", "")
                if not p.seller_name:
                    p.seller_name = seller or brand
                p.extra_data["brand_from_detail"] = brand
                p.extra_data["seller_from_detail"] = seller
                if detail.get("bsr_categories"):
                    p.extra_data["bsr_categories"] = detail["bsr_categories"]
                if detail.get("description"):
                    p.extra_data["description"] = detail["description"]
                logger.debug(
                    "Enriched ASIN %s → seller=%r, brand=%r, bsr_cats=%d",
                    p.external_id, seller, brand,
                    len(detail.get("bsr_categories", [])),
                )

    def _load_cached_descriptions(self, asins: list[str]) -> dict[str, str]:
        """Return {asin: description} for already stored Amazon products."""
        try:
            from marketradar.app.models import Product, Platform

            platform = Platform.objects.filter(scraper_key=self.SCRAPER_KEY).first()
            if not platform:
                return {}

            rows = (
                Product.objects
                .filter(platform=platform, external_id__in=asins)
                .values_list("external_id", "extra_data")
            )
            data: dict[str, str] = {}
            for external_id, extra in rows:
                if not isinstance(extra, dict):
                    continue
                desc = str(extra.get("description", "")).strip()
                if desc:
                    data[str(external_id)] = desc
            return data
        except Exception:
            logger.debug("Could not load cached descriptions — continuing without cache.")
            return {}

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

    def _fetch_product_detail(self, asin: str, credit_type: str = "Enrichment") -> dict | None:
        """Fetch brand/seller/BSR for a single ASIN via SerpApi amazon_product engine.

        Returns ``{"brand": ..., "seller": ..., "bsr_categories": [...]}`` or *None* on failure.
        Uses 1 SerpApi credit.
        """
        try:
            raw = self._search({
                "engine": "amazon_product",
                "asin": asin,
                "amazon_domain": "amazon.de",
            }, credit_type=credit_type)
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
            # Extract BSR categories from product_details
            product_details = raw.get("product_details", {})
            bsr_raw = (
                product_details.get("best_sellers_rank")
                or raw.get("bestsellers_rank")
                or raw.get("best_sellers_rank")
                or (product_info.get("best_sellers_rank") if product_info else None)
                or []
            )
            bsr_categories = _extract_bsr_list(bsr_raw)
            # Extract product description from feature bullets, free text, and key attributes
            description_parts = []
            about_item = raw.get("about_item", []) or raw.get("feature_snippets", []) or raw.get("about_this_item", [])
            if about_item and isinstance(about_item, list):
                description_parts = [str(f) for f in about_item[:7]]  # first 7 bullets
            if not description_parts:
                desc = raw.get("description", "") or product_info.get("description", "")
                if desc:
                    description_parts = [str(desc)[:500]]
            description_parts.extend(
                _extract_attribute_description_parts(raw, product_info, product_details)
            )
            # Keep order, drop empties/duplicates
            deduped_parts: list[str] = []
            seen_parts: set[str] = set()
            for part in description_parts:
                text = str(part).strip()
                if not text:
                    continue
                key = text.lower()
                if key in seen_parts:
                    continue
                seen_parts.add(key)
                deduped_parts.append(text)
            description = " | ".join(deduped_parts)
            return {"brand": brand, "seller": seller, "bsr_categories": bsr_categories, "description": description}
        except Exception as exc:
            logger.warning("Detail fetch failed for ASIN %s: %s", asin, exc)
            return None


def _extract_attribute_description_parts(raw: dict, product_info: dict, product_details: dict) -> list[str]:
    """Build text snippets from Amazon attribute tables for scoring/search.

    This captures structured fields like product form (e.g. ``Granulat``),
    flavor, age range, and specific uses even when the bullet description is
    empty. The returned strings are appended to the stored description.
    """
    candidate_sources = [
        product_info or {},
        product_details or {},
        raw.get("product_results", {}) or {},
    ]
    wanted_keys = {
        "form", "item_form", "format", "geschmacksrichtung",
        "flavor", "flavour", "age_range_description",
        "altersspektrum", "specific_uses_for_product",
        "specific_uses", "usage", "verwendung",
        "spezifische verwendungsmöglichkeiten für produkt",
        "artikelform", "geschmack", "empfohlenes_alter",
        "spezifische_einsatzbereiche", "tierart", "rasse_empfehlung",
        "ingredients", "zutaten", "material_feature",
        "material_features", "special_ingredients",
    }

    parts: list[str] = []
    seen: set[str] = set()
    for source in candidate_sources:
        if not isinstance(source, dict):
            continue
        for key, value in source.items():
            normalized_key = str(key).strip().lower()
            if normalized_key not in wanted_keys:
                continue
            value_text = _stringify_detail_value(value)
            if not value_text:
                continue
            part = f"{key}: {value_text}"
            low = part.lower()
            if low in seen:
                continue
            seen.add(low)
            parts.append(part)
    return parts


def _stringify_detail_value(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
        return ", ".join(items)
    if isinstance(value, dict):
        items = []
        for k, v in value.items():
            text = str(v).strip()
            if text:
                items.append(f"{k}: {text}")
        return ", ".join(items)
    return str(value).strip()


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


def _extract_bsr_list(bsr) -> list[dict]:
    """Extract all BSR categories with ranks from SerpApi data.

    Handles multiple SerpApi response formats:
    - List of dicts with ``extracted_rank`` + ``text`` (product detail page)
    - List of dicts with ``category`` + ``rank`` (search results)
    - Single dict variant of either format

    Returns a list of ``{"category": ..., "rank": ...}`` dicts.
    """
    import re
    if not bsr:
        return []
    items = bsr if isinstance(bsr, list) else [bsr] if isinstance(bsr, dict) else []
    result = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        rank = _safe_int(entry.get("extracted_rank") or entry.get("rank"))
        category = entry.get("category", "")
        if not category:
            # Parse category from text like "Nr. 187 in Drogerie & Körperpflege ..."
            text = entry.get("text", "")
            m = re.search(r"Nr\.?\s*[\d.]+\s+in\s+(.+?)(?:\s*\(|$)", text)
            if m:
                category = m.group(1).strip()
        if category:
            result.append({"category": category, "rank": rank})
    return result


def _extract_bsr_category(item: dict) -> str:
    """Extract first BSR category from Amazon item data."""
    cats = _extract_bsr_list(item.get("best_sellers_rank"))
    return cats[0]["category"] if cats else ""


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
