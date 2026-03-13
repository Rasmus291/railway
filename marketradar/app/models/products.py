from django.db import models
from marketradar.app.signals import generate_canonical_id


class Product(models.Model):
    platform = models.ForeignKey(
        "app.Platform",
        on_delete=models.CASCADE,
        related_name="products",
    )
    brand = models.ForeignKey(
        "app.Brand",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    seller_name = models.CharField(max_length=255, blank=True, default="")
    external_id = models.CharField(max_length=255)
    name = models.CharField(max_length=500)
    url = models.URLField(max_length=2000, blank=True, default="")
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default="EUR")
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    review_count = models.IntegerField(null=True, blank=True)
    category = models.CharField(max_length=255, blank=True, default="")
    rank = models.PositiveIntegerField(null=True, blank=True, help_text="Product rank/position (e.g. Amazon BSR or search result position).")
    rank_category = models.CharField(max_length=255, blank=True, default="", help_text="Category for the rank (e.g. Amazon BSR category).")
    exact_sales = models.PositiveIntegerField(null=True, blank=True, help_text="Exact sales count directly scraped from platform (e.g. eBay 'X sold').")
    min_sales = models.PositiveIntegerField(null=True, blank=True, help_text="Verified minimum sales (e.g. Amazon '1K+ bought in past month').")
    estimated_sales = models.PositiveIntegerField(null=True, blank=True, help_text="Estimated sales count calculated via estimation logic.")
    estimated_sales_30d = models.PositiveIntegerField(null=True, blank=True, help_text="Estimated monthly sales based on review count changes over the last 30 days.")
    estimated_sales_combined = models.PositiveIntegerField(null=True, blank=True, help_text="Best single sales estimate combining all sources (exact > min > 30d-delta > static).")
    canonical_id = models.CharField(max_length=255, blank=True, default="", help_text="Internal canonical product ID for cross-platform matching.")
    extra_data = models.JSONField(default=dict, blank=True)

    MANUAL_RELEVANCE_CHOICES = [
        ("sehr_streng", "Sehr streng"),
        ("streng", "Streng"),
        ("normal", "Normal"),
        ("locker", "Locker"),
        ("sehr_locker", "Sehr locker"),
        ("irrelevant", "Irrelevant"),
    ]
    manual_relevance = models.CharField(
        max_length=20,
        choices=MANUAL_RELEVANCE_CHOICES,
        null=True,
        blank=True,
        help_text="Manual relevance override. Null = automatic scoring.",
    )

    first_seen_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_seen_at"]
        unique_together = [("platform", "external_id")]

    def __str__(self):
        return self.name