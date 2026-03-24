from __future__ import annotations

from typing import Any

from django.utils import timezone
from rest_framework.test import APIRequestFactory

from marketradar.app.models import AutomationProfile


def run_automation_profile(profile: AutomationProfile) -> dict[str, Any]:
    from marketradar.app.views.api import trigger_scrape

    keywords = profile.keywords_list
    platforms = list(profile.platforms.filter(is_active=True))

    if not platforms:
        return {"error": "No platforms configured.", "runs": [], "errors": []}
    if not keywords:
        return {"error": "No keywords configured.", "runs": [], "errors": []}

    factory = APIRequestFactory()
    runs: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for platform in platforms:
        for keyword in keywords:
            payload = {"platform_id": platform.id, "query": keyword}
            request = factory.post("/api/scrape/", payload, format="json")
            response = trigger_scrape(request)
            if response.status_code >= 400:
                errors.append({
                    "platform": platform.name,
                    "keyword": keyword,
                    "error": response.data,
                })
                continue
            runs.append({
                "platform": platform.name,
                "keyword": keyword,
                "result": response.data,
            })

    profile.last_run_at = timezone.now()
    profile.save(update_fields=["last_run_at"])

    return {
        "runs": runs,
        "errors": errors,
        "last_run_at": profile.last_run_at,
    }
