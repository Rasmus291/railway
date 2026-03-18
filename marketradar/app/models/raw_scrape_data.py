from django.db import models


class RawScrapeData(models.Model):
    """Stores the complete, unprocessed JSON for every product found during a scrape."""

    scrape_result = models.ForeignKey(
        "app.ScrapeResult",
        on_delete=models.CASCADE,
        related_name="raw_data",
    )
    external_id = models.CharField(max_length=255)
    raw_data = models.JSONField()
    raw_markdown = models.TextField(
        blank=True, default="",
        help_text="Raw Firecrawl markdown before parsing (empty for API-based scrapers).",
    )
    scraped_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scraped_at"]

    def __str__(self):
        return f"Raw {self.external_id} @ {self.scraped_at:%Y-%m-%d %H:%M}"
