from __future__ import annotations

from django.db import models


class AutomationProfile(models.Model):
    name = models.CharField(max_length=200)
    platforms = models.ManyToManyField("app.Platform", related_name="automation_profiles", blank=True)
    keywords_text = models.TextField(blank=True, default="")
    frequency_hours = models.PositiveIntegerField(
        default=24,
        help_text="How often this automated scrape should run, in hours.",
    )
    is_active = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name

    @property
    def keywords_list(self) -> list[str]:
        raw = (self.keywords_text or "").replace(",", "\n").replace(";", "\n")
        values: list[str] = []
        seen: set[str] = set()
        for line in raw.splitlines():
            keyword = line.strip()
            key = keyword.lower()
            if not keyword or key in seen:
                continue
            seen.add(key)
            values.append(keyword)
        return values
