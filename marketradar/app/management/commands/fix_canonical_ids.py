"""Convert all canonical_ids to P-format (P000001, P000002, …).

Handles three cases:
1. UUID-format canonical_ids → convert to P-format (preserving groups)
2. Empty canonical_ids → assign new P-format IDs
3. P-format already → skip (no change)

Usage:
    python manage.py fix_canonical_ids
    python manage.py fix_canonical_ids --dry-run
"""

import re
from collections import defaultdict

from django.core.management.base import BaseCommand
from django.db.models import Q

from marketradar.app.models import Product


class Command(BaseCommand):
    help = "Convert all canonical_ids to P-format (P000001, P000002, …)"

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show what would be changed without actually changing anything.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        prefix = "[DRY-RUN] " if dry_run else ""

        # ── Step 1: Find the current max P-format ID ──────────────────
        last_seq = (
            Product.objects
            .filter(canonical_id__regex=r"^P\d+$")
            .order_by("-canonical_id")
            .values_list("canonical_id", flat=True)
            .first()
        )
        next_id = int(last_seq[1:]) + 1 if last_seq else 1
        self.stdout.write(f"Current max P-ID: {last_seq or 'none'}, next: P{next_id:06d}")

        # ── Step 2: Convert UUID groups ───────────────────────────────
        # Products sharing the same UUID should get the same P-format ID
        uuid_products = Product.objects.filter(
            canonical_id__regex=r"^[0-9a-f]{8}-[0-9a-f]{4}-"
        )
        uuid_count = uuid_products.count()
        self.stdout.write(f"Found {uuid_count} products with UUID canonical_ids")

        # Group by UUID
        uuid_groups = defaultdict(list)
        for p in uuid_products.only("id", "canonical_id", "name"):
            uuid_groups[p.canonical_id].append(p)

        converted = 0
        for old_uuid, products in uuid_groups.items():
            new_id = f"P{next_id:06d}"
            next_id += 1
            names = ", ".join(p.name[:40] for p in products[:3])
            self.stdout.write(
                f"  {prefix}{old_uuid} → {new_id} ({len(products)} products: {names})"
            )
            if not dry_run:
                Product.objects.filter(canonical_id=old_uuid).update(canonical_id=new_id)
            converted += len(products)

        self.stdout.write(self.style.SUCCESS(
            f"{prefix}Converted {converted} UUID products in {len(uuid_groups)} groups"
        ))

        # ── Step 3: Assign IDs to empty canonical_ids ─────────────────
        empty_products = Product.objects.filter(
            Q(canonical_id="") | Q(canonical_id__isnull=True)
        )
        empty_count = empty_products.count()
        self.stdout.write(f"Found {empty_count} products with empty canonical_ids")

        assigned = 0
        for p in empty_products.only("id", "name").iterator():
            new_id = f"P{next_id:06d}"
            next_id += 1
            if not dry_run:
                Product.objects.filter(id=p.id).update(canonical_id=new_id)
            assigned += 1

        self.stdout.write(self.style.SUCCESS(
            f"{prefix}Assigned P-IDs to {assigned} empty products"
        ))

        # ── Summary ──────────────────────────────────────────────────
        total = Product.objects.count()
        p_format = Product.objects.filter(canonical_id__regex=r"^P\d+$").count()
        self.stdout.write(f"\n{prefix}Summary: {p_format}/{total} products now have P-format IDs")
