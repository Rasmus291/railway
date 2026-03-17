"""Management command: enrich_amazon_descriptions

Re-fetches Amazon product details (including description/feature-bullets)
for all DB products on the Amazon platform that are missing a description
in extra_data.

Usage:
    python manage.py enrich_amazon_descriptions          # all without description
    python manage.py enrich_amazon_descriptions --limit 20
    python manage.py enrich_amazon_descriptions --dry-run
    python manage.py enrich_amazon_descriptions --force  # re-fetch even if description exists
"""
from __future__ import annotations

import logging
import time

from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Enrich existing Amazon DB products with descriptions via SerpAPI."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit", type=int, default=0,
            help="Max number of products to process (0 = all)."
        )
        parser.add_argument(
            "--dry-run", action="store_true",
            help="Print which products would be updated, without making API calls."
        )
        parser.add_argument(
            "--force", action="store_true",
            help="Re-fetch even if extra_data['description'] is already set."
        )
        parser.add_argument(
            "--delay", type=float, default=1.0,
            help="Seconds to wait between API calls (default: 1.0)."
        )

    def handle(self, *args, **options):
        from marketradar.app.models import Product, Platform
        from marketradar.app.scrapers.amazon import AmazonScraper

        limit = options["limit"]
        dry_run = options["dry_run"]
        force = options["force"]
        delay = options["delay"]

        platform = Platform.objects.filter(scraper_key="amazon_de").first()
        if not platform:
            self.stderr.write("No Amazon platform configured in DB.")
            return

        qs = Product.objects.filter(platform=platform).exclude(external_id="")

        if not force:
            # Only products without description
            products = [
                p for p in qs
                if not (p.extra_data or {}).get("description")
            ]
        else:
            products = list(qs)

        if limit:
            products = products[:limit]

        self.stdout.write(
            f"Found {len(products)} Amazon products {'(all, force mode)' if force else 'without description'}."
        )

        if dry_run:
            for p in products:
                asin = p.external_id
                self.stdout.write(f"  [dry-run] Would enrich: {p.name[:60]} (ASIN={asin})")
            self.stdout.write(f"Dry-run complete — {len(products)} products would be updated.")
            return

        scraper = AmazonScraper()
        updated = 0
        failed = 0

        for i, p in enumerate(products, 1):
            asin = p.external_id
            self.stdout.write(
                f"[{i}/{len(products)}] Fetching ASIN {asin}: {p.name[:55]}..."
            )
            detail = scraper._fetch_product_detail(asin)
            if detail is None:
                self.stderr.write(f"  FAILED for ASIN {asin}")
                failed += 1
            else:
                changed = False
                extra = dict(p.extra_data or {})

                if detail.get("description"):
                    extra["description"] = detail["description"]
                    changed = True
                    self.stdout.write(
                        f"  description: {detail['description'][:80]}..."
                    )
                else:
                    self.stdout.write("  (no description found)")

                if detail.get("bsr_categories") and not extra.get("bsr_categories"):
                    extra["bsr_categories"] = detail["bsr_categories"]
                    changed = True

                if detail.get("brand") and not extra.get("brand_from_detail"):
                    extra["brand_from_detail"] = detail["brand"]
                    changed = True

                if detail.get("seller") and not extra.get("seller_from_detail"):
                    extra["seller_from_detail"] = detail["seller"]
                    changed = True

                if changed:
                    p.extra_data = extra
                    p.save(update_fields=["extra_data"])
                    updated += 1

            if i < len(products):
                time.sleep(delay)

        self.stdout.write(
            self.style.SUCCESS(
                f"\nDone: {updated} updated, {failed} failed out of {len(products)} total."
            )
        )
