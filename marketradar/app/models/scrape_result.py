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
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RUNNING,
    )
    products_found = models.IntegerField(default=0)
    products_new = models.IntegerField(default=0)
    products_updated = models.IntegerField(default=0)
    query = models.CharField(max_length=500, blank=True, default="", help_text="Search keyword used for this scrape")
    pages_scraped = models.IntegerField(null=True, blank=True, help_text="Number of pages scraped")
    duration_seconds = models.FloatField(null=True, blank=True)
    credits_used = models.IntegerField(null=True, blank=True, help_text="API credits consumed by this scrape")
    credit_breakdown = models.JSONField(null=True, blank=True, help_text="Breakdown of credit usage by type")
    error_message = models.TextField(blank=True, default="")
    scraped_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-scraped_at"]

    def __str__(self):
        return f"{self.platform.name} – {self.status} @ {self.scraped_at:%Y-%m-%d %H:%M}"
