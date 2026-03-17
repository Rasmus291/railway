"""Reassign canonical_ids using improved size-variant grouping.

Runs find_size_variant() on all products and merges those that are now
recognised as size variants into the same canonical_id group.

This is useful after improving the strip_quantity_from_name() or
find_size_variant() logic — it retroactively fixes historical products
without requiring a re-scrape.

Usage:
    python manage.py reassign_canonical_ids
    python manage.py reassign_canonical_ids --dry-run
"""

from django.core.management.base import BaseCommand

from marketradar.app.models import Product
from marketradar.app.shared.product_matcher import find_size_variant


class Command(BaseCommand):
    help = "Reassign canonical_ids using improved size-variant grouping."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be changed without actually changing anything.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        prefix = "[DRY-RUN] " if dry_run else ""

        self.stdout.write(f"Running size-variant grouping (multi-pass)…\n")

        total_merged = 0
        pass_num = 0

        while True:
            pass_num += 1
            products = list(Product.objects.select_related("brand", "platform").all())
            self.stdout.write(f"Pass {pass_num}: {len(products)} products")

            pass_merged = 0
            already_merged: set[str] = set()

            for product in products:
                if product.canonical_id in already_merged:
                    continue

                match = find_size_variant(product)
                if not match or not match.canonical_id:
                    continue
                if match.canonical_id == product.canonical_id:
                    continue
                if match.canonical_id in already_merged:
                    continue

                # Always merge into the LOWER P-number for deterministic results.
                try:
                    pid_a = int(product.canonical_id[1:])
                    pid_b = int(match.canonical_id[1:])
                except (ValueError, IndexError):
                    pid_a, pid_b = 0, 1

                if pid_a <= pid_b:
                    winner_id = product.canonical_id
                    loser_id = match.canonical_id
                else:
                    winner_id = match.canonical_id
                    loser_id = product.canonical_id

                self.stdout.write(
                    f"  {prefix}Merge: "
                    f"'{product.name[:55]}' ({product.canonical_id}) → {winner_id}  "
                    f"[matches '{match.name[:55]}']"
                )
                if not dry_run:
                    Product.objects.filter(canonical_id=loser_id).update(
                        canonical_id=winner_id
                    )
                already_merged.add(loser_id)
                pass_merged += 1

            total_merged += pass_merged
            if pass_merged == 0:
                break  # no more merges — done
            if pass_num >= 10:
                self.stdout.write(self.style.WARNING("Stopped after 10 passes."))
                break

        self.stdout.write(
            self.style.SUCCESS(
                f"\n{prefix}Done after {pass_num} passes. "
                f"Merged {total_merged} products into existing groups."
            )
        )
