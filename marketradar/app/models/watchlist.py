from django.db import models


class Watchlist(models.Model):
    """A named watchlist that can contain multiple products."""

    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Watchlist"
        verbose_name_plural = "Watchlists"

    def __str__(self):
        return self.name


class WatchlistEntry(models.Model):
    """A product added to a named watchlist."""

    watchlist = models.ForeignKey(
        Watchlist,
        on_delete=models.CASCADE,
        related_name="entries",
        null=True,
        blank=True,
    )
    product = models.ForeignKey(
        "app.Product",
        on_delete=models.CASCADE,
        related_name="watchlist_entries",
    )
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        unique_together = [("watchlist", "product")]
        verbose_name = "Watchlist Entry"
        verbose_name_plural = "Watchlist Entries"

    def __str__(self):
        return f"{self.watchlist.name}: {self.product.name}"
