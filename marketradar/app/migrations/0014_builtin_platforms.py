"""Data migration: create built-in platforms.

Ensures every fresh database automatically has the core platforms
that are hard-coded in the scraper registry. Existing platforms are
left untouched (get_or_create).
"""

from django.db import migrations


# (scraper_key, name, website_url)
BUILTIN_PLATFORMS = [
    ("amazon_de", "Amazon DE", "https://www.amazon.de"),
    ("ebay_de", "eBay DE", "https://www.ebay.de"),
    ("google_shopping", "Google Shopping", "https://shopping.google.com"),
    ("google_search_products", "Google Search Products", "https://www.google.com"),
    ("firecrawl_site", "Firecrawl Site", ""),
    ("otto_de", "Otto DE", "https://www.otto.de"),
    ("shop_apotheke", "Shop Apotheke", "https://www.shop-apotheke.com"),
    ("rewe_de", "REWE DE", "https://www.rewe.de"),
    ("kaufland_de", "Kaufland DE", "https://www.kaufland.de"),
]


def create_platforms(apps, schema_editor):
    Platform = apps.get_model("app", "Platform")
    for scraper_key, name, website_url in BUILTIN_PLATFORMS:
        Platform.objects.get_or_create(
            scraper_key=scraper_key,
            defaults={
                "name": name,
                "website_url": website_url,
                "is_active": True,
            },
        )


def remove_platforms(apps, schema_editor):
    Platform = apps.get_model("app", "Platform")
    keys = [k for k, _, _ in BUILTIN_PLATFORMS]
    Platform.objects.filter(scraper_key__in=keys).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("app", "0013_platform_needs_js_render"),
    ]

    operations = [
        migrations.RunPython(create_platforms, remove_platforms),
    ]
