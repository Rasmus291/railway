from django.db import models


class ScrapeResult(models.Model):

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"
        RUNNING = "running", "Running"

    platform = models.ForeignKey(
        "app.Platform",
        on_delete=models.CASCADE,
        related_name="scrape_results",
        db_column="competitor_id",  # legacy column from Competitor → Platform rename
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RUNNING,
    )
    products_found = models.IntegerField(default=0)
    products_new = models.IntegerField(default=0)
    products_updated = models.IntegerField(default=0)
    duration_seconds = models.FloatField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    scraped_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scraped_at"]

    def __str__(self):
        return f"{self.platform.name} – {self.status} @ {self.scraped_at:%Y-%m-%d %H:%M}"
