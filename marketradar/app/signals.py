"""Django signals for the app.

Automatically creates a KPISnapshot after a ScrapeResult is saved
with status ``success``.  This is decoupled from the view layer so
it works regardless of how the scrape is triggered (sync API, async
API, management command, etc.).
"""

from __future__ import annotations

import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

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
        snapshot = KPISnapshot.create_from_competitor(
            competitor=instance.competitor,
            scrape_result=instance,
        )
        instance._kpi_snapshot_created = True
        logger.info(
            "KPISnapshot %d created for competitor '%s' (scrape_result=%d)",
            snapshot.id,
            instance.competitor.name,
            instance.id,
        )
    except Exception:
        logger.exception(
            "Failed to create KPISnapshot for scrape_result %d", instance.id
        )
