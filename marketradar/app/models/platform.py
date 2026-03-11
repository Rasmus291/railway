from django.db import models


class Platform(models.Model):
    name = models.CharField(max_length=255)
    website_url = models.URLField(max_length=500, blank=True, default="")
    scraper_key = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        db_table = "app_competitor"  # legacy table name from Competitor → Platform rename

    def __str__(self):
        return self.name
