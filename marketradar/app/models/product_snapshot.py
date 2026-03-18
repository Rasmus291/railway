from django.db import models


class ProductSnapshot(models.Model):
    """Historical record of a product's state captured during a scrape run.

    Each time a product is seen in a scrape, a snapshot is created to track
    price, rank, rating, and other metrics over time.  Change deltas are
    computed relative to the previous snapshot of the same product.
    """

    product = models.ForeignKey(
        "app.Product",
        on_delete=models.CASCADE,
        related_name="snapshots",
    )
    scrape_result = models.ForeignKey(
        "app.ScrapeResult",
        on_delete=models.CASCADE,
        related_name="product_snapshots",
        null=True,
        blank=True,
    )

    # --- Tracked values (snapshot of current state) ---
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=10, default="EUR")
    rating = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    review_count = models.IntegerField(null=True, blank=True)
    rank = models.PositiveIntegerField(null=True, blank=True)
    rank_category = models.CharField(max_length=255, blank=True, default="")
    seller_name = models.CharField(max_length=255, blank=True, default="")

    # --- Change tracking (vs. previous snapshot) ---
    is_new = models.BooleanField(
        default=False,
        help_text="True if the product was first seen in this scrape run.",
    )
    price_changed = models.BooleanField(default=False)
    price_previous = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
    )
    price_delta = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True,
        help_text="Current price minus previous price.",
    )
    rank_changed = models.BooleanField(default=False)
    rank_previous = models.PositiveIntegerField(null=True, blank=True)
    rank_delta = models.IntegerField(
        null=True, blank=True,
        help_text="Current rank minus previous rank (negative = improved).",
    )
    rating_changed = models.BooleanField(default=False)
    rating_previous = models.DecimalField(
        max_digits=3, decimal_places=1, null=True, blank=True,
    )
    review_count_changed = models.BooleanField(default=False)
    review_count_previous = models.IntegerField(null=True, blank=True)
    review_count_delta = models.IntegerField(
        null=True, blank=True,
        help_text="Current review_count minus previous review_count.",
    )

    captured_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-captured_at"]
        indexes = [
            models.Index(fields=["product", "-captured_at"], name="idx_snap_prod_date"),
        ]

    def __str__(self):
        label = "NEU" if self.is_new else "UPDATE"
        return f"{self.product.name} – {label} @ {self.captured_at:%Y-%m-%d %H:%M}"

    @classmethod
    def create_from_scrape(cls, product, scrape_result=None, *, is_new=False):
        """Create a snapshot from the current product state, computing deltas.

        Args:
            product: The Product instance (already saved with current values).
            scrape_result: Optional ScrapeResult FK.
            is_new: True if the product was just created in this scrape.

        Returns:
            The created ProductSnapshot instance.
        """
        prev = (
            cls.objects
            .filter(product=product, scrape_result__isnull=False)
            .order_by("-captured_at")
            .first()
        )

        price_changed = False
        price_previous = None
        price_delta = None
        rank_changed = False
        rank_previous = None
        rank_delta = None
        rating_changed = False
        rating_previous = None
        review_count_changed = False
        review_count_previous = None
        review_count_delta = None

        if prev and not is_new:
            # Price change detection
            if prev.price is not None and product.price is not None:
                if prev.price != product.price:
                    price_changed = True
                    price_previous = prev.price
                    price_delta = product.price - prev.price
            elif prev.price != product.price:
                price_changed = True
                price_previous = prev.price

            # Rank change detection
            if prev.rank is not None and product.rank is not None:
                if prev.rank != product.rank:
                    rank_changed = True
                    rank_previous = prev.rank
                    rank_delta = product.rank - prev.rank
            elif prev.rank != product.rank:
                rank_changed = True
                rank_previous = prev.rank

            # Rating change detection
            if prev.rating is not None and product.rating is not None:
                if prev.rating != product.rating:
                    rating_changed = True
                    rating_previous = prev.rating
            elif prev.rating != product.rating:
                rating_changed = True
                rating_previous = prev.rating

            # Review count change detection
            if prev.review_count is not None and product.review_count is not None:
                if prev.review_count != product.review_count:
                    review_count_changed = True
                    review_count_previous = prev.review_count
                    review_count_delta = product.review_count - prev.review_count
            elif prev.review_count != product.review_count:
                review_count_changed = True
                review_count_previous = prev.review_count

        return cls.objects.create(
            product=product,
            scrape_result=scrape_result,
            price=product.price,
            currency=product.currency,
            rating=product.rating,
            review_count=product.review_count,
            rank=product.rank,
            rank_category=product.rank_category,
            seller_name=product.seller_name,
            is_new=is_new,
            price_changed=price_changed,
            price_previous=price_previous,
            price_delta=price_delta,
            rank_changed=rank_changed,
            rank_previous=rank_previous,
            rank_delta=rank_delta,
            rating_changed=rating_changed,
            rating_previous=rating_previous,
            review_count_changed=review_count_changed,
            review_count_previous=review_count_previous,
            review_count_delta=review_count_delta,
            captured_at=None,  # auto_now_add handles this
        )
