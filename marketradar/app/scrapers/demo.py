from __future__ import annotations

import random

from .base import BaseScraper
from .dataclasses import ScrapedProduct
from .registry import registry


class DemoScraper(BaseScraper):
    """Returns fake products for testing without any external API."""

    SCRAPER_KEY = "demo"
    SCRAPER_NAME = "Demo Scraper"

    _SAMPLE_PRODUCTS = [
        ("DEMO-001", "Aloe Vera Saft Bio 1L", 12.99),
        ("DEMO-002", "Vitamin D3 Tropfen 50ml", 18.49),
        ("DEMO-003", "Omega-3 Fischoel Kapseln 120 St", 24.95),
        ("DEMO-004", "Kurkuma Extrakt 90 Kapseln", 15.90),
        ("DEMO-005", "Kollagen Pulver 300g", 29.99),
    ]

    def scrape(self, query: str) -> list[ScrapedProduct]:
        results: list[ScrapedProduct] = []
        for idx, (ext_id, name, base_price) in enumerate(self._SAMPLE_PRODUCTS):
            noise = round(random.uniform(-2.0, 2.0), 2)
            raw = {
                "id": ext_id,
                "name": name,
                "base_price": base_price,
                "query": query,
            }
            results.append(
                ScrapedProduct(
                    external_id=ext_id,
                    name=f"{name} ({query})",
                    url=f"https://demo.example.com/products/{ext_id}",
                    price=round(base_price + noise, 2),
                    currency="EUR",
                    rating=round(random.uniform(3.5, 5.0), 1),
                    review_count=random.randint(10, 500),
                    category="Demo",
                    rank=idx + 1,
                    rank_category="Demo",
                    raw_item=raw,
                )
            )
        return results


# Self-register
registry.register(DemoScraper.SCRAPER_KEY, DemoScraper)
