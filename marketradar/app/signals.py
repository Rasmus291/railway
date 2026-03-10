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
def create_kpi_snapshot_on_success(sender, instance, **kwargs):
    """Create a KPISnapshot whenever a ScrapeResult finishes successfully."""
    if instance.status != "success":
        return

    from marketradar.app.models import KPISnapshot

    # Avoid duplicate snapshots (e.g. if save() is called multiple times)
    if hasattr(instance, "_kpi_snapshot_created"):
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
