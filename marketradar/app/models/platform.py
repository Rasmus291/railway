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
    needs_js_render = models.BooleanField(
        default=False,
        help_text=(
            "Enable for JavaScript-heavy SPAs (e.g. dm.de). "
            "Adds Firecrawl browser actions (wait + scroll) so async product "
            "data loads before extraction. Uses ~5× more Firecrawl credits."
        ),
    )
    product_url_regex = models.CharField(
        max_length=500, blank=True, default="",
        help_text=(
            "Optional regex that product URLs must match. "
            "Used to filter out category/navigation links during scraping. "
            r"E.g. '/\d{5,}' for DocMorris (PDE numbers)."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
