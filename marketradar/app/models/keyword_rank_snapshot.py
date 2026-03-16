"""KeywordRankSnapshot – tracks per-keyword ranking position over time.

Each scrape that produces a product for a specific keyword creates one
record here.  This allows tracking the rank history for a product/keyword
combination independently of the global `product.rank` field.
"""
from django.db import models


class KeywordRankSnapshot(models.Model):
    """Historical record of a product's position for a specific keyword query."""

    product = models.ForeignKey(
        "app.Product",
        on_delete=models.CASCADE,
        related_name="keyword_rank_snapshots",
    )
    scrape_result = models.ForeignKey(
        "app.ScrapeResult",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="keyword_rank_snapshots",
    )
    keyword = models.CharField(
        max_length=500,
        db_index=True,
        help_text="The exact search keyword used to find this product.",
    )
    rank = models.PositiveIntegerField(
        help_text="Position in search results for this keyword (1 = first).",
    )
    captured_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-captured_at"]
        indexes = [
            models.Index(
                fields=["product", "keyword", "-captured_at"],
                name="idx_kwrank_prod_kw_date",
            ),
        ]

    def __str__(self):
        return (
            f"{self.product.name[:40]} | {self.keyword} | "
            f"Pos. {self.rank} @ {self.captured_at:%Y-%m-%d}"
        )
