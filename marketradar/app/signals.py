"""Django signals for the app.

Automatically creates a KPISnapshot after a ScrapeResult is saved
with status ``success``.  This is decoupled from the view layer so
it works regardless of how the scrape is triggered (sync API, async
API, management command, etc.).
"""

from __future__ import annotations

import logging

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.apps import apps

logger = logging.getLogger(__name__)


@receiver(post_save, sender="app.ScrapeResult")
def create_kpi_snapshot_on_success(sender, instance, created, **kwargs):
    """Create a KPISnapshot whenever a ScrapeResult finishes successfully.

    The snapshot is created only when products have been persisted, i.e.
    when ``products_new`` or ``products_updated`` are > 0.  This avoids
    capturing an empty snapshot on the initial ``ScrapeResult.create()``
    call that happens *before* products are upserted.
    """
    if instance.status != "success":
        return

    # Only fire after products have been persisted (second save)
    if created:
        return  # first save — products not yet persisted

    if not (instance.products_new or instance.products_updated):
        return  # no product changes — skip

    from marketradar.app.models import KPISnapshot

    # Avoid duplicate snapshots if save() is called more than twice
    if KPISnapshot.objects.filter(scrape_result=instance).exists():
        return

    try:
        snapshot = KPISnapshot.create_from_platform(
            platform=instance.platform,
            scrape_result=instance,
        )
        instance._kpi_snapshot_created = True
        logger.info(
            "KPISnapshot %d created for platform '%s' (scrape_result=%d)",
            snapshot.id,
            instance.platform.name,
            instance.id,
        )
    except Exception:
        logger.exception(
            "Failed to create KPISnapshot for scrape_result %d", instance.id
        )


@receiver(pre_save, sender="app.Product")
def generate_canonical_id(sender, instance, **kwargs):
    if not instance.canonical_id:
        Product = apps.get_model("app", "Product")
        last_product = Product.objects.order_by("-id").first()
        next_id = (
            int(last_product.canonical_id[1:]) + 1
            if last_product and last_product.canonical_id
            else 1
        )
        instance.canonical_id = f"P{next_id:06d}"
