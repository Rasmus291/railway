from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ScrapedProduct:
    """Intermediate representation of a product coming from any scraper."""

    external_id: str
    name: str
    url: str = ""
    seller_name: str = ""
    price: float | None = None
    currency: str = "EUR"
    rating: float | None = None
    review_count: int | None = None
    category: str = ""
    rank: int | None = None
    rank_category: str = ""
    exact_sales: int | None = None
    min_sales: int | None = None
    estimated_sales: int | None = None
    extra_data: dict = field(default_factory=dict)
    raw_item: dict = field(default_factory=dict)
    raw_markdown: str = ""


@dataclass
class ScrapeReport:
    """Summary of a single scrape run."""

    products_found: int = 0
    products_new: int = 0
    products_updated: int = 0
    duration_seconds: float = 0.0
    credits_used: int = 0
    credit_breakdown: dict = field(default_factory=dict)
    pages_scraped: int = 0
    error_message: str = ""
    success: bool = True
