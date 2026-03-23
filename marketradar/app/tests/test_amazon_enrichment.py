"""Tests for Amazon seller/brand enrichment via SerpApi amazon_product engine.

Run with:  python manage.py test marketradar.app.tests.test_amazon_enrichment -v2
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch, call

from django.test import TestCase, override_settings

from marketradar.app.scrapers.amazon import AmazonScraper
from marketradar.app.scrapers.dataclasses import ScrapedProduct


def _make_product(asin: str, seller_name: str = "", extra_data: dict | None = None) -> ScrapedProduct:
    """Helper: create a minimal ScrapedProduct."""
    return ScrapedProduct(
        external_id=asin,
        name=f"Product {asin}",
        seller_name=seller_name,
        extra_data=extra_data or {},
    )


class TestEnrichSellerBrand(TestCase):
    """Unit tests for AmazonScraper._enrich_seller_brand()."""

    def setUp(self):
        self.scraper = AmazonScraper()

    # ── skips enrichment when all products already have seller_name ──

    def test_skip_when_all_have_seller(self):
        products = [_make_product("A1", seller_name="Seller A", extra_data={"description": "desc", "bsr_categories": [{"category": "Cat", "rank": 1}]})]
        with patch.object(self.scraper, "_fetch_product_detail") as mock_fetch:
            self.scraper._enrich_seller_brand(products)
            mock_fetch.assert_not_called()

    def test_skip_when_empty_list(self):
        with patch.object(self.scraper, "_fetch_product_detail") as mock_fetch:
            self.scraper._enrich_seller_brand([])
            mock_fetch.assert_not_called()

    # ── uses DB cache to avoid API calls ──

    def test_uses_db_cache(self):
        products = [
            _make_product("A1", extra_data={"description": "desc", "bsr_categories": [{"category": "Cat", "rank": 1}]}),
            _make_product("A2", extra_data={"description": "desc", "bsr_categories": [{"category": "Cat", "rank": 2}]}),
        ]
        with patch.object(
            self.scraper, "_load_cached_sellers", return_value={"A1": "Cached Brand", "A2": "Cached Seller"}
        ) as mock_cache, patch.object(self.scraper, "_fetch_product_detail") as mock_fetch:
            self.scraper._enrich_seller_brand(products)
            mock_cache.assert_called_once()
            mock_fetch.assert_not_called()  # no API calls needed
            self.assertEqual(products[0].seller_name, "Cached Brand")
            self.assertEqual(products[1].seller_name, "Cached Seller")

    # ── calls API only for uncached ASINs ──

    def test_api_called_only_for_uncached(self):
        products = [
            _make_product("A1", extra_data={"description": "desc", "bsr_categories": [{"category": "Cat", "rank": 1}]}),
            _make_product("A2"),
            _make_product("A3"),
        ]
        with patch.object(
            self.scraper, "_load_cached_sellers", return_value={"A1": "Cached"}
        ), patch.object(
            self.scraper, "_fetch_product_detail",
            side_effect=[
                {"brand": "Brand2", "seller": ""},
                {"brand": "", "seller": "Seller3"},
            ],
        ) as mock_fetch:
            self.scraper._enrich_seller_brand(products)
            # A1 from cache, A2 and A3 from API
            self.assertEqual(mock_fetch.call_count, 2)
            mock_fetch.assert_any_call("A2")
            mock_fetch.assert_any_call("A3")
            self.assertEqual(products[0].seller_name, "Cached")
            self.assertEqual(products[1].seller_name, "Brand2")  # brand as fallback
            self.assertEqual(products[2].seller_name, "Seller3")

    # ── seller takes precedence over brand ──

    def test_seller_preferred_over_brand(self):
        products = [_make_product("A1")]
        with patch.object(
            self.scraper, "_load_cached_sellers", return_value={}
        ), patch.object(
            self.scraper, "_fetch_product_detail",
            return_value={"brand": "BrandX", "seller": "SellerX"},
        ):
            self.scraper._enrich_seller_brand(products)
            self.assertEqual(products[0].seller_name, "SellerX")

    # ── gracefully handles API failure ──

    def test_api_failure_leaves_seller_empty(self):
        products = [_make_product("A1")]
        with patch.object(
            self.scraper, "_load_cached_sellers", return_value={}
        ), patch.object(
            self.scraper, "_fetch_product_detail", return_value=None
        ):
            self.scraper._enrich_seller_brand(products)
            self.assertEqual(products[0].seller_name, "")  # unchanged

    # ── extra_data populated on success ──

    def test_extra_data_populated(self):
        products = [_make_product("A1")]
        with patch.object(
            self.scraper, "_load_cached_sellers", return_value={}
        ), patch.object(
            self.scraper, "_fetch_product_detail",
            return_value={"brand": "BrandX", "seller": "SellerX"},
        ):
            self.scraper._enrich_seller_brand(products)
            self.assertEqual(products[0].extra_data["brand_from_detail"], "BrandX")
            self.assertEqual(products[0].extra_data["seller_from_detail"], "SellerX")


class TestFetchProductDetail(TestCase):
    """Tests for AmazonScraper._fetch_product_detail() response parsing."""

    def setUp(self):
        self.scraper = AmazonScraper()

    def test_parses_brand_from_product_information(self):
        raw_response = {
            "product_information": {"brand": "Centrum"},
            "product_results": {},
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["brand"], "Centrum")

    def test_parses_brand_from_product_results_fallback(self):
        raw_response = {
            "product_information": {},
            "product_results": {"brand": "FallbackBrand"},
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["brand"], "FallbackBrand")

    def test_parses_seller_from_buybox_winner(self):
        raw_response = {
            "product_information": {},
            "buybox_winner": {
                "seller": {"name": "Amazon.de", "link": "..."},
            },
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["seller"], "Amazon.de")

    def test_parses_seller_as_string(self):
        raw_response = {
            "product_information": {},
            "buybox_winner": {"seller": "DirectSellerName"},
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["seller"], "DirectSellerName")

    def test_handles_missing_buybox(self):
        raw_response = {"product_information": {"brand": "SomeBrand"}}
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["brand"], "SomeBrand")
            self.assertEqual(result["seller"], "")

    def test_returns_none_on_exception(self):
        with patch.object(self.scraper, "_search", side_effect=RuntimeError("API error")):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertIsNone(result)

    def test_includes_form_attributes_in_description(self):
        raw_response = {
            "product_information": {
                "Form": "Granulat",
                "Geschmacksrichtung": "Kräuter",
            },
            "product_details": {
                "Spezifische Verwendungsmöglichkeiten für Produkt": "Haut und Fell Gesundheit",
            },
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertIn("Form: Granulat", result["description"])
            self.assertIn("Geschmacksrichtung: Kräuter", result["description"])
            self.assertIn("Spezifische Verwendungsmöglichkeiten für Produkt: Haut und Fell Gesundheit", result["description"])

    def test_combines_bullets_and_attributes_without_duplicates(self):
        raw_response = {
            "about_item": ["Vitalstoffkonzentrat mit Kräutern", "Vitalstoffkonzentrat mit Kräutern"],
            "product_information": {"Form": "Granulat"},
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertEqual(result["description"].count("Vitalstoffkonzentrat mit Kräutern"), 1)
            self.assertIn("Form: Granulat", result["description"])

    def test_includes_german_product_detail_keys_in_description(self):
        raw_response = {
            "product_details": {
                "artikelform": "Granulat",
                "geschmack": "Kräutern",
                "empfohlenes_alter": "Alle Altersstufen",
                "spezifische_einsatzbereiche": "Haut und Fell Gesundheit",
            },
        }
        with patch.object(self.scraper, "_search", return_value=raw_response):
            result = self.scraper._fetch_product_detail("B005T2FTKA")
            self.assertIn("artikelform: Granulat", result["description"])
            self.assertIn("geschmack: Kräutern", result["description"])
            self.assertIn("empfohlenes_alter: Alle Altersstufen", result["description"])
            self.assertIn("spezifische_einsatzbereiche: Haut und Fell Gesundheit", result["description"])


class TestScrapeEnrichDetailsParam(TestCase):
    """Tests that enrich_details param flows correctly through scrape()."""

    def setUp(self):
        self.scraper = AmazonScraper()

    def test_enrich_not_called_by_default(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_seller_brand"
        ) as mock_enrich:
            self.scraper.scrape("test query")
            mock_enrich.assert_not_called()

    def test_enrich_called_when_true(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_seller_brand"
        ) as mock_enrich:
            self.scraper.scrape("test query", enrich_details=True)
            mock_enrich.assert_called_once()

    def test_enrich_not_called_when_false(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_seller_brand"
        ) as mock_enrich:
            self.scraper.scrape("test query", enrich_details=False)
            mock_enrich.assert_not_called()


class TestScrapeDescriptionEnrichmentParam(TestCase):
    """Tests that enrich_descriptions controls description detail calls."""

    def setUp(self):
        self.scraper = AmazonScraper()

    def test_description_enrich_not_called_by_default(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_missing_descriptions"
        ) as mock_desc:
            self.scraper.scrape("test query")
            mock_desc.assert_not_called()

    def test_description_enrich_called_when_true(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_missing_descriptions"
        ) as mock_desc:
            self.scraper.scrape("test query", enrich_descriptions=True)
            mock_desc.assert_called_once()

    def test_description_enrich_not_called_when_false(self):
        with patch.object(
            self.scraper, "_search_all_pages", return_value=[]
        ), patch.object(
            self.scraper, "_enrich_missing_descriptions"
        ) as mock_desc:
            self.scraper.scrape("test query", enrich_descriptions=False)
            mock_desc.assert_not_called()


class TestLoadCachedSellers(TestCase):
    """Tests for DB cache layer."""

    def setUp(self):
        self.scraper = AmazonScraper()

    def test_returns_empty_dict_when_no_platform(self):
        # No Amazon platform in test DB
        result = self.scraper._load_cached_sellers(["A1", "A2"])
        self.assertEqual(result, {})

    def test_returns_cached_sellers_from_db(self):
        from marketradar.app.models import Platform, Product

        platform = Platform.objects.filter(scraper_key="amazon_de").first()
        if not platform:
            platform = Platform.objects.create(
                name="Amazon DE", scraper_key="amazon_de"
            )
        Product.objects.create(
            platform=platform, external_id="A1", name="Test Product",
            seller_name="Known Seller",
        )
        Product.objects.create(
            platform=platform, external_id="A2", name="Test Product 2",
            seller_name="",  # empty — should not be returned
        )
        result = self.scraper._load_cached_sellers(["A1", "A2", "A3"])
        self.assertEqual(result, {"A1": "Known Seller"})

    def test_ignores_products_from_other_platforms(self):
        from marketradar.app.models import Platform, Product

        amazon = Platform.objects.filter(scraper_key="amazon_de").first()
        if not amazon:
            amazon = Platform.objects.create(name="Amazon DE", scraper_key="amazon_de")
        ebay = Platform.objects.create(name="eBay DE", scraper_key="ebay_de")
        Product.objects.create(
            platform=ebay, external_id="A1", name="eBay Product",
            seller_name="eBay Seller",
        )
        result = self.scraper._load_cached_sellers(["A1"])
        self.assertEqual(result, {})  # eBay product should not be returned
