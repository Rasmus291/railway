from django.db import models


class KPISnapshot(models.Model):
    """Point-in-time snapshot of key performance indicators for a platform.

    One row is created per platform after every successful scrape run so
    that trends (price changes, rating evolution, product count) can be
    tracked over time.
    """

    platform = models.ForeignKey(
        "app.Platform",
        on_delete=models.CASCADE,
        related_name="kpi_snapshots",
        db_column="competitor_id",  # legacy column from Competitor → Platform rename
    )

    # ── product-level KPIs (aggregated at snapshot time) ──
    product_count = models.PositiveIntegerField(
        default=0,
        help_text="Total number of active products at the time of the snapshot.",
    )
    avg_price = models.FloatField(
        null=True,
        blank=True,
        help_text="Average product price (EUR).",
    )
    min_price = models.FloatField(
        null=True,
        blank=True,
        help_text="Lowest product price (EUR).",
    )
    max_price = models.FloatField(
        null=True,
        blank=True,
        help_text="Highest product price (EUR).",
    )
    avg_rating = models.FloatField(
        null=True,
        blank=True,
        help_text="Average product rating (0–5).",
    )
    total_reviews = models.PositiveIntegerField(
        default=0,
        help_text="Sum of all product review counts.",
    )

    # ── scrape metadata ──
    scrape_result = models.OneToOneField(
        "app.ScrapeResult",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="kpi_snapshot",
        help_text="The scrape run that triggered this snapshot.",
    )

    # ── timestamps ──
    captured_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        help_text="When this snapshot was taken.",
    )

    class Meta:
        ordering = ["-captured_at"]
        indexes = [
            models.Index(
                fields=["platform", "-captured_at"],
                name="idx_kpi_comp_date",
            ),
        ]

    def __str__(self) -> str:
        return f"KPI {self.platform} @ {self.captured_at:%Y-%m-%d %H:%M}"

    # ── factory helper ───────────────────────────────────────────────
    @classmethod
    def create_from_platform(cls, platform, scrape_result=None):
        """Aggregate current product data and persist a new snapshot.

        Call after a successful scrape to record the platform's KPIs.
        """
        from django.db.models import Avg, Min, Max, Sum

        products = platform.products.all()
        aggregates = products.aggregate(
            avg_price=Avg("price"),
            min_price=Min("price"),
            max_price=Max("price"),
            avg_rating=Avg("rating"),
            total_reviews=Sum("review_count"),
        )

        return cls.objects.create(
            platform=platform,
            product_count=products.count(),
            avg_price=aggregates["avg_price"],
            min_price=aggregates["min_price"],
            max_price=aggregates["max_price"],
            avg_rating=round(aggregates["avg_rating"], 2)
            if aggregates["avg_rating"] is not None
            else None,
            total_reviews=aggregates["total_reviews"] or 0,
            scrape_result=scrape_result,
        )
