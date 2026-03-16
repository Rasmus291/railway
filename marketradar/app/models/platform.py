from django.db import models


class Platform(models.Model):
    name = models.CharField(max_length=255)
    website_url = models.URLField(max_length=500, blank=True, default="")
    search_url_pattern = models.CharField(
        max_length=500, blank=True, default="",
        help_text="Search URL template, e.g. https://www.example.de/search?query={query}",
    )
    scraper_key = models.CharField(max_length=100, blank=True, default="")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
