from django.db import models


class Brand(models.Model):
    """A product brand (e.g. 'LaVita', 'Doppelherz').

    Brands are extracted from scraped product data and normalised so
    that the same brand across different platforms shares one record.
    """

    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
