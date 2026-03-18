from django.apps import AppConfig


class MarketRadarAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'marketradar.app'
    label = 'app'

    def ready(self):
        import marketradar.app.signals  # noqa: F401 — register signal handlers

        # Register LaVita keyword filter in the shared filter pipeline
        from marketradar.app.shared.filters import register_filter
        from marketradar.app.shared.lavita_filter import lavita_keyword_filter
        register_filter("lavita_keywords", lavita_keyword_filter)

        # Ensure all platforms from fixtures/platforms.json exist in DB
        from django.db import OperationalError, ProgrammingError
        try:
            _ensure_builtin_platforms()
        except (OperationalError, ProgrammingError):
            pass  # DB not ready yet (e.g. first migrate)


def _ensure_builtin_platforms():
    """Create platforms from the JSON fixture if they don't exist yet."""
    import json
    from pathlib import Path
    from marketradar.app.models.platform import Platform

    fixture_path = Path(__file__).parent / "fixtures" / "platforms.json"
    if not fixture_path.exists():
        return

    with open(fixture_path, "r", encoding="utf-8") as f:
        platforms = json.load(f)

    for entry in platforms:
        scraper_key = entry.get("scraper_key", "")
        website_url = entry.get("website_url", "")
        # Match by website_url domain for firecrawl_search platforms, by scraper_key for dedicated ones
        if scraper_key != "firecrawl_search":
            Platform.objects.get_or_create(
                scraper_key=scraper_key,
                defaults={
                    "name": entry["name"],
                    "website_url": website_url,
                    "is_active": True,
                },
            )
        elif website_url:
            from urllib.parse import urlparse
            domain = urlparse(website_url).netloc.lower()
            if not Platform.objects.filter(website_url__icontains=domain).exists():
                Platform.objects.create(
                    name=entry["name"],
                    website_url=website_url,
                    scraper_key=scraper_key,
                    is_active=True,
                )
