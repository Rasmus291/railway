"""Standalone function-based API views."""

from __future__ import annotations

import threading
from decimal import Decimal

from django.db.models import Avg, Count, Min, Max
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status

from marketradar.app.models import Platform, Product, ProductSnapshot, KeywordRankSnapshot, RawScrapeData, ScrapeResult
from marketradar.app.scrapers.registry import registry
from marketradar.app.search_backends import generate_all_variants
from marketradar.app.shared.product_matcher import assign_canonical_id
from marketradar.app.shared.sales_estimator import (
    estimate_sales_for_product,
    estimate_sales_30d_rolling,
    estimate_sales_combined,
)


def _standard_platform_kpis(platform: Platform) -> dict:
    """Return the standard KPI block for one platform."""
    product_qs = Product.objects.filter(platform=platform)
    product_agg = product_qs.aggregate(
        total_products=Count("id"),
        avg_price=Avg("price"),
        avg_rating=Avg("rating"),
        min_price=Min("price"),
        max_price=Max("price"),
    )
    return {
        "platform_id": platform.id,
        "platform_name": platform.name,
        "total_scrapes": ScrapeResult.objects.filter(platform=platform).count(),
        **product_agg,
    }


# ------------------------------------------------------------------
# trigger_scrape  (synchronous)
# ------------------------------------------------------------------

@api_view(["POST"])
def trigger_scrape(request):
    """Run a scraper synchronously and persist results."""
    scraper_key = request.data.get("scraper_key")
    query = request.data.get("query", "")
    target_url = (request.data.get("target_url") or "").strip()
    platform_id = request.data.get("platform_id") or request.data.get("competitor_id")
    page_limit = request.data.get("page_limit")
    enrich_details = request.data.get("enrich_details", False)

    if not platform_id:
        return Response(
            {"error": "platform_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        platform = Platform.objects.get(pk=platform_id)
    except Platform.DoesNotExist:
        return Response(
            {"error": "Platform not found."}, status=status.HTTP_404_NOT_FOUND
        )

    # Fallback: use platform's website_url if no target_url provided
    if not target_url and platform.website_url:
        target_url = platform.website_url

    # Auto-resolve scraper_key from platform if not provided
    if not scraper_key:
        scraper_key = platform.scraper_key
    if not scraper_key:
        return Response(
            {"error": "Platform has no scraper_key configured and none was provided."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        scraper = registry.get_instance(scraper_key)
    except KeyError:
        return Response(
            {"error": f"Unknown scraper_key: {scraper_key}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if hasattr(scraper, "set_max_pages"):
        try:
            scraper.set_max_pages(page_limit)
        except Exception as exc:
            return Response(
                {"error": f"Invalid page_limit: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    # Generate umlaut/ASCII variants and scrape each separately
    expand_variants = request.data.get("expand_variants", True)
    if expand_variants and query:
        query_variants = generate_all_variants(query)
    else:
        query_variants = [query] if query else [""]

    all_products: list = []
    seen_external_ids: set = set()
    product_source_queries: dict = {}  # external_id → list of query variants
    product_source_ranks: dict = {}    # external_id → {variant: best_rank}
    total_duration = 0.0
    total_credits = 0
    total_pages = 0
    combined_breakdown: dict = {}
    all_success = True
    errors: list[str] = []
    variant_stats: list[dict] = []

    for variant_query in query_variants:
        products, report = scraper.run(
            variant_query,
            target_url=target_url,
            enrich_details=enrich_details,
            platform_id=platform.id,
        )
        total_duration += report.duration_seconds
        total_credits += report.credits_used
        total_pages += report.pages_scraped
        for k, v in report.credit_breakdown.items():
            combined_breakdown[k] = combined_breakdown.get(k, 0) + v

        if not report.success:
            all_success = False
            if report.error_message:
                errors.append(f"{variant_query}: {report.error_message}")
            continue

        variant_new = 0
        for p in products:
            # Track which query variants found each product
            product_source_queries.setdefault(p.external_id, []).append(variant_query)
            # Track best rank per keyword variant
            if p.rank is not None:
                ranks = product_source_ranks.setdefault(p.external_id, {})
                prev_rank = ranks.get(variant_query)
                ranks[variant_query] = min(prev_rank, p.rank) if prev_rank is not None else p.rank
            if p.external_id not in seen_external_ids:
                seen_external_ids.add(p.external_id)
                all_products.append(p)
                variant_new += 1

        variant_stats.append({
            "query": variant_query,
            "found": report.products_found,
            "unique_new": variant_new,
        })

    # Build combined report
    combined_report_success = all_success or len(all_products) > 0

    # Persist scrape result
    sr = ScrapeResult.objects.create(
        platform=platform,
        status="success" if combined_report_success else "failed",
        products_found=len(all_products),
        query=query or "",
        pages_scraped=total_pages or None,
        duration_seconds=round(total_duration, 3),
        credits_used=total_credits or None,
        credit_breakdown=combined_breakdown or None,
        error_message="; ".join(errors) if errors else "",
    )

    # Stage 1: Persist raw data
    for p in all_products:
        if p.raw_item or p.raw_markdown:
            RawScrapeData.objects.create(
                scrape_result=sr,
                external_id=p.external_id,
                raw_data=p.raw_item or {},
                raw_markdown=p.raw_markdown,
            )

    # Stage 2: Upsert products + create snapshots
    new_count = 0
    updated_count = 0
    now_iso = timezone.now().isoformat()
    for p in all_products:
        # Merge source queries into extra_data
        extra = dict(p.extra_data or {})
        extra["found_via_queries"] = product_source_queries.get(p.external_id, [])

        # Track per-keyword first-seen timestamps (set once only, never overwritten).
        # This powers "first time a keyword found this product" queries.
        kw_first_seen = extra.get("keyword_first_seen", {})
        for variant in product_source_queries.get(p.external_id, []):
            if variant not in kw_first_seen:
                kw_first_seen[variant] = now_iso
        extra["keyword_first_seen"] = kw_first_seen

        # Preserve existing fields if scrape returned empty values
        new_thumb = extra.get("thumbnail", "")
        existing = Product.objects.filter(
            platform=platform, external_id=p.external_id,
        ).values("extra_data", "seller_name", "rating", "review_count").first()
        if existing and not new_thumb:
            extra["thumbnail"] = (existing.get("extra_data") or {}).get("thumbnail", "")

        seller_value = (p.seller_name or "").strip()
        if not seller_value and existing:
            seller_value = (existing.get("seller_name") or "").strip()

        rating_value = Decimal(str(p.rating)) if p.rating is not None else None
        if rating_value is None and existing:
            rating_value = existing.get("rating")

        review_count_value = p.review_count
        if review_count_value is None and existing:
            review_count_value = existing.get("review_count")

        _obj, created = Product.objects.update_or_create(
            platform=platform,
            external_id=p.external_id,
            defaults={
                "name": (p.name or "")[:500],
                "url": p.url,
                "seller_name": seller_value,
                "price": Decimal(str(p.price)) if p.price is not None else None,
                "currency": p.currency,
                "rating": rating_value,
                "review_count": review_count_value,
                "category": p.category,
                "rank": p.rank,
                "rank_category": p.rank_category,
                "exact_sales": p.exact_sales,
                "min_sales": p.min_sales,
                "estimated_sales": p.estimated_sales,
                "extra_data": extra,
                "last_seen_at": timezone.now(),
            },
        )
        if created:
            new_count += 1
        else:
            updated_count += 1
        ProductSnapshot.create_from_scrape(
            product=_obj, scrape_result=sr, is_new=created,
        )

        # Estimate sales from review data
        est = estimate_sales_for_product(_obj)
        if est is not None:
            _obj.estimated_sales = est
        est_30d = estimate_sales_30d_rolling(_obj)
        if est_30d is not None:
            _obj.estimated_sales_30d = est_30d
        est_combined = estimate_sales_combined(_obj)
        if est_combined is not None:
            _obj.estimated_sales_combined = est_combined
        if any(v is not None for v in (est, est_30d, est_combined)):
            _obj.save(update_fields=["estimated_sales", "estimated_sales_30d", "estimated_sales_combined"])

        # Cross-platform canonical ID assignment
        assign_canonical_id(_obj)

        # KeywordRankSnapshot: one record per keyword variant that found this product
        for variant, best_rank in product_source_ranks.get(p.external_id, {}).items():
            KeywordRankSnapshot.objects.create(
                product=_obj,
                scrape_result=sr,
                keyword=variant,
                rank=best_rank,
            )

    sr.products_new = new_count
    sr.products_updated = updated_count
    sr.save(update_fields=["products_new", "products_updated"])

    return Response(
        {
            "scrape_result_id": sr.id,
            "products_found": len(all_products),
            "products_new": new_count,
            "products_updated": updated_count,
            "duration_seconds": round(total_duration, 3),
            "credits_used": total_credits,
            "success": combined_report_success,
            "errors": errors,
            "kpis": _standard_platform_kpis(platform),
            "page_limit": page_limit,
            "variant_queries": variant_stats,
        },
        status=status.HTTP_201_CREATED,
    )


# ------------------------------------------------------------------
# trigger_scrape_async  (fire-and-forget in a thread)
# ------------------------------------------------------------------

@api_view(["POST"])
def trigger_scrape_async(request):
    """Kick off a scrape in a background thread and return immediately."""
    scraper_key = request.data.get("scraper_key")
    query = request.data.get("query", "")
    target_url = (request.data.get("target_url") or "").strip()
    platform_id = request.data.get("platform_id") or request.data.get("competitor_id")
    page_limit = request.data.get("page_limit")
    enrich_details = request.data.get("enrich_details", False)

    if not platform_id:
        return Response(
            {"error": "platform_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        platform = Platform.objects.get(pk=platform_id)
    except Platform.DoesNotExist:
        return Response(
            {"error": "Platform not found."}, status=status.HTTP_404_NOT_FOUND
        )

    # Fallback: use platform's website_url if no target_url provided
    if not target_url and platform.website_url:
        target_url = platform.website_url

    # Auto-resolve scraper_key from platform if not provided
    if not scraper_key:
        scraper_key = platform.scraper_key
    if not scraper_key:
        return Response(
            {"error": "Platform has no scraper_key configured and none was provided."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        registry.get(scraper_key)  # validate key exists
    except KeyError:
        return Response(
            {"error": f"Unknown scraper_key: {scraper_key}"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    sr = ScrapeResult.objects.create(platform=platform, status="running")

    def _run():
        scraper = registry.get_instance(scraper_key)
        if hasattr(scraper, "set_max_pages"):
            scraper.set_max_pages(page_limit)

        # Generate umlaut/ASCII variants and scrape each separately
        query_variants = generate_all_variants(query) if query else [""]

        all_products: list = []
        seen_external_ids: set = set()
        product_source_queries: dict = {}  # external_id → list of query variants
        product_source_ranks: dict = {}    # external_id → {variant: best_rank}
        total_duration = 0.0
        total_credits = 0
        total_pages = 0
        combined_breakdown: dict = {}
        all_success = True
        errors: list[str] = []

        for variant_query in query_variants:
            products, report = scraper.run(
                variant_query,
                target_url=target_url,
                enrich_details=enrich_details,
                platform_id=platform.id,
            )
            total_duration += report.duration_seconds
            total_credits += report.credits_used
            total_pages += report.pages_scraped
            for k, v in report.credit_breakdown.items():
                combined_breakdown[k] = combined_breakdown.get(k, 0) + v

            if not report.success:
                all_success = False
                if report.error_message:
                    errors.append(f"{variant_query}: {report.error_message}")
                continue

            for p in products:
                product_source_queries.setdefault(p.external_id, []).append(variant_query)
                if p.rank is not None:
                    ranks = product_source_ranks.setdefault(p.external_id, {})
                    prev_rank = ranks.get(variant_query)
                    ranks[variant_query] = min(prev_rank, p.rank) if prev_rank is not None else p.rank
                if p.external_id not in seen_external_ids:
                    seen_external_ids.add(p.external_id)
                    all_products.append(p)

        combined_success = all_success or len(all_products) > 0

        # Stage 1: Persist raw data
        for p in all_products:
            if p.raw_item:
                RawScrapeData.objects.create(
                    scrape_result=sr,
                    external_id=p.external_id,
                    raw_data=p.raw_item,
                )

        # Stage 2: Upsert products + create snapshots
        new_count = 0
        updated_count = 0
        now_iso = timezone.now().isoformat()
        for p in all_products:
            extra = dict(p.extra_data or {})
            extra["found_via_queries"] = product_source_queries.get(p.external_id, [])

            kw_first_seen = extra.get("keyword_first_seen", {})
            for variant in product_source_queries.get(p.external_id, []):
                if variant not in kw_first_seen:
                    kw_first_seen[variant] = now_iso
            extra["keyword_first_seen"] = kw_first_seen

            kw_ranks = extra.get("keyword_ranks", {})
            for variant, best_rank in product_source_ranks.get(p.external_id, {}).items():
                kw_ranks[variant] = best_rank
            extra["keyword_ranks"] = kw_ranks

            # Preserve existing fields if scrape returned empty values
            new_thumb = extra.get("thumbnail", "")
            existing = Product.objects.filter(
                platform=platform, external_id=p.external_id,
            ).values("extra_data", "seller_name", "rating", "review_count").first()
            if existing and not new_thumb:
                extra["thumbnail"] = (existing.get("extra_data") or {}).get("thumbnail", "")

            seller_value = (p.seller_name or "").strip()
            if not seller_value and existing:
                seller_value = (existing.get("seller_name") or "").strip()

            rating_value = Decimal(str(p.rating)) if p.rating is not None else None
            if rating_value is None and existing:
                rating_value = existing.get("rating")

            review_count_value = p.review_count
            if review_count_value is None and existing:
                review_count_value = existing.get("review_count")

            _obj, created = Product.objects.update_or_create(
                platform=platform,
                external_id=p.external_id,
                defaults={
                    "name": (p.name or "")[:500],
                    "url": p.url,
                    "seller_name": seller_value,
                    "price": Decimal(str(p.price)) if p.price is not None else None,
                    "currency": p.currency,
                    "rating": rating_value,
                    "review_count": review_count_value,
                    "category": p.category,
                    "rank": p.rank,
                    "rank_category": p.rank_category,
                    "exact_sales": p.exact_sales,
                    "min_sales": p.min_sales,
                    "estimated_sales": p.estimated_sales,
                    "extra_data": extra,
                    "last_seen_at": timezone.now(),
                },
            )
            if created:
                new_count += 1
            else:
                updated_count += 1

            # Stage 3: Historical snapshot (must happen before estimation so deltas are available)
            ProductSnapshot.create_from_scrape(
                product=_obj, scrape_result=sr, is_new=created,
            )

            # Estimate sales from review data
            est = estimate_sales_for_product(_obj)
            if est is not None:
                _obj.estimated_sales = est
            est_30d = estimate_sales_30d_rolling(_obj)
            if est_30d is not None:
                _obj.estimated_sales_30d = est_30d
            est_combined = estimate_sales_combined(_obj)
            if est_combined is not None:
                _obj.estimated_sales_combined = est_combined
            if any(v is not None for v in (est, est_30d, est_combined)):
                _obj.save(update_fields=["estimated_sales", "estimated_sales_30d", "estimated_sales_combined"])

            # Cross-platform canonical ID assignment
            assign_canonical_id(_obj)

            # KeywordRankSnapshot: one record per keyword variant that found this product
            for variant, best_rank in product_source_ranks.get(p.external_id, {}).items():
                KeywordRankSnapshot.objects.create(
                    product=_obj,
                    scrape_result=sr,
                    keyword=variant,
                    rank=best_rank,
                )

        sr.status = "success" if combined_success else "failed"
        sr.products_found = len(all_products)
        sr.products_new = new_count
        sr.products_updated = updated_count
        sr.query = query or ""
        sr.pages_scraped = total_pages or None
        sr.duration_seconds = round(total_duration, 3)
        sr.credits_used = total_credits or None
        sr.credit_breakdown = combined_breakdown or None
        sr.error_message = "; ".join(errors) if errors else ""
        sr.save()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()

    return Response(
        {"scrape_result_id": sr.id, "status": "running"},
        status=status.HTTP_202_ACCEPTED,
    )


# ------------------------------------------------------------------
# available_scrapers
# ------------------------------------------------------------------

@api_view(["GET"])
def available_scrapers(request):
    """List all registered scraper keys and names."""
    all_scrapers = registry.list_all()
    data = [
        {"key": key, "name": cls.SCRAPER_NAME}
        for key, cls in all_scrapers.items()
    ]
    return Response(data)


# ------------------------------------------------------------------
# kpis
# ------------------------------------------------------------------

@api_view(["GET"])
def kpis(request):
    """Return high-level KPIs across all products."""
    data = {
        "total_platforms": Platform.objects.filter(is_active=True).count(),
        "total_products": Product.objects.count(),
        "total_scrapes": ScrapeResult.objects.count(),
    }
    agg = Product.objects.aggregate(
        avg_price=Avg("price"),
        min_price=Min("price"),
        max_price=Max("price"),
        avg_rating=Avg("rating"),
    )
    data.update(agg)
    return Response(data)


# ------------------------------------------------------------------
# kpi_comparison
# ------------------------------------------------------------------

@api_view(["GET"])
def kpi_comparison(request):
    """Return per-platform KPIs for comparison."""
    rows = (
        Platform.objects.filter(is_active=True)
        .annotate(
            product_count=Count("products"),
            avg_price=Avg("products__price"),
            avg_rating=Avg("products__rating"),
        )
        .values("id", "name", "product_count", "avg_price", "avg_rating")
    )
    return Response(list(rows))


# ------------------------------------------------------------------
# add_website  (auto-create Platform from URL)
# ------------------------------------------------------------------

@api_view(["POST"])
def add_website(request):
    """Auto-create a Platform from a website URL.

    Input:  {"url": "https://www.dm.de", "name": "DM"}
    Output: {"id": 9, "name": "DM", "website_url": "https://www.dm.de", ...}

    If a platform with the same domain already exists, returns it instead.
    The new platform uses the ``firecrawl_search`` scraper and is immediately
    ready to scrape by keyword.
    """
    from urllib.parse import urlparse

    url = (request.data.get("url") or "").strip()
    name = (request.data.get("name") or "").strip()

    if not url:
        return Response(
            {"error": "url is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    parsed = urlparse(url)
    if not parsed.netloc:
        # Try adding https://
        url = "https://" + url
        parsed = urlparse(url)
    if not parsed.netloc:
        return Response(
            {"error": "Invalid URL."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    domain = parsed.netloc.lower()
    website_url = f"{parsed.scheme}://{domain}"

    if not name:
        # Derive name from domain: "www.dm.de" → "DM DE"
        parts = domain.replace("www.", "").split(".")
        name = " ".join(p.upper() for p in parts if p)

    platform, created = Platform.objects.get_or_create(
        website_url__icontains=domain,
        defaults={
            "name": name,
            "website_url": website_url,
            "scraper_key": "firecrawl_search",
            "is_active": True,
        },
    )

    # Persist to fixtures so other installs get this platform too
    if created:
        _save_platform_to_fixture(platform)

    return Response({
        "id": platform.id,
        "name": platform.name,
        "website_url": platform.website_url,
        "scraper_key": platform.scraper_key,
        "is_active": platform.is_active,
        "created": created,
    }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


def _save_platform_to_fixture(platform):
    """Append a new platform to fixtures/platforms.json for persistence."""
    import json
    from pathlib import Path

    fixture_path = Path(__file__).resolve().parent.parent / "fixtures" / "platforms.json"
    fixture_path.parent.mkdir(exist_ok=True)

    entries = []
    if fixture_path.exists():
        with open(fixture_path, "r", encoding="utf-8") as f:
            entries = json.load(f)

    # Check if already present (by website_url domain)
    from urllib.parse import urlparse
    new_domain = urlparse(platform.website_url).netloc.lower()
    for entry in entries:
        existing_domain = urlparse(entry.get("website_url", "")).netloc.lower()
        if existing_domain and existing_domain == new_domain:
            return  # Already in fixture

    entries.append({
        "scraper_key": platform.scraper_key,
        "name": platform.name,
        "website_url": platform.website_url,
    })

    with open(fixture_path, "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=4, ensure_ascii=False)


# ------------------------------------------------------------------
# health
# ------------------------------------------------------------------

@api_view(["GET"])
def health(request):
    """Simple health-check endpoint."""
    return Response({"status": "ok"})


# ------------------------------------------------------------------
# scrape credit history (for bar chart on scrape page)
# ------------------------------------------------------------------

@api_view(["GET"])
def scrape_credit_history(request):
    """Return recent scrape results with credit usage for charting."""
    limit = min(int(request.query_params.get("limit", 30)), 100)
    qs = ScrapeResult.objects.order_by("-scraped_at")[:limit]
    results = []
    for sr in qs:
        results.append({
            "id": sr.id,
            "platform": sr.platform.name if sr.platform else "",
            "scraper_key": sr.platform.scraper_key if sr.platform else "",
            "status": sr.status,
            "query": sr.query or "",
            "pages_scraped": sr.pages_scraped,
            "products_found": sr.products_found,
            "credits_used": sr.credits_used,
            "credit_breakdown": sr.credit_breakdown,
            "duration_seconds": sr.duration_seconds,
            "scraped_at": sr.scraped_at.isoformat() if sr.scraped_at else None,
        })
    return Response(results)


@api_view(["GET"])
def serpapi_account(request):
    """Return SerpApi credit usage from the account endpoint."""
    import requests as http_requests
    from django.conf import settings as django_settings

    api_key = getattr(django_settings, "SERPAPI_KEY", "")
    if not api_key:
        return Response({"error": "SERPAPI_KEY not configured."}, status=500)

    try:
        r = http_requests.get(
            "https://serpapi.com/account.json",
            params={"api_key": api_key},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
        return Response({
            "plan_name": data.get("plan_name", ""),
            "searches_per_month": data.get("searches_per_month"),
            "total_searches_left": data.get("total_searches_left"),
            "this_month_usage": data.get("this_month_usage"),
            "this_hour_searches": data.get("this_hour_searches"),
            "last_hour_searches": data.get("last_hour_searches"),
        })
    except Exception as exc:
        return Response({"error": str(exc)}, status=502)


@api_view(["GET"])
def firecrawl_account(request):
    """Return Firecrawl credit usage from the team endpoint."""
    import requests as http_requests
    from django.conf import settings as django_settings

    api_key = getattr(django_settings, "FIRECRAWL_API_KEY", "")
    if not api_key:
        return Response({"error": "FIRECRAWL_API_KEY not configured."}, status=500)

    headers = {"Authorization": f"Bearer {api_key}"}

    try:
        # Current credit balance
        r = http_requests.get(
            "https://api.firecrawl.dev/v2/team/credit-usage",
            headers=headers,
            timeout=10,
        )
        r.raise_for_status()
        data = r.json().get("data", {})

        remaining = data.get("remainingCredits") or 0
        plan_credits = data.get("planCredits") or 0

        # Historical usage this billing period — to compute total credits
        credits_used = 0
        try:
            rh = http_requests.get(
                "https://api.firecrawl.dev/v2/team/credit-usage/historical",
                headers=headers,
                timeout=10,
            )
            rh.raise_for_status()
            periods = rh.json().get("periods", [])
            if periods:
                credits_used = periods[-1].get("creditsUsed", 0) or 0
        except Exception:
            pass  # historical endpoint is optional; degrade gracefully

        # Total = plan_credits (paid plans) or remaining + used (free plans)
        total_credits = plan_credits if plan_credits > 0 else remaining + credits_used

        return Response({
            "remaining_credits": remaining,
            "plan_credits": plan_credits,
            "total_credits": total_credits,
            "credits_used": credits_used,
            "billing_period_start": data.get("billingPeriodStart"),
            "billing_period_end": data.get("billingPeriodEnd"),
        })
    except Exception as exc:
        return Response({"error": str(exc)}, status=502)


@api_view(["GET"])
def api_keys_status(request):
    """Return configured API key availability (masked), without exposing secrets."""
    from django.conf import settings as django_settings

    def _mask(value: str) -> str:
        token = (value or "").strip()
        if not token:
            return ""
        if len(token) <= 8:
            return token[:2] + "***"
        return f"{token[:4]}***{token[-4:]}"

    keys = {
        "SERPAPI_KEY": getattr(django_settings, "SERPAPI_KEY", ""),
        "FIRECRAWL_API_KEY": getattr(django_settings, "FIRECRAWL_API_KEY", ""),
        "APIFY_TOKEN": getattr(django_settings, "APIFY_TOKEN", ""),
        "RESEND_API_KEY": getattr(django_settings, "RESEND_API_KEY", ""),
    }

    response = {
        name: {
            "configured": bool((raw or "").strip()),
            "masked": _mask(raw),
        }
        for name, raw in keys.items()
    }
    return Response(response)


# ------------------------------------------------------------------
# Watchlists (named collections)
# ------------------------------------------------------------------

@api_view(["GET"])
def watchlists_list(request):
    """Return all watchlists with entry counts."""
    from marketradar.app.models import Watchlist

    wls = Watchlist.objects.annotate(
        entry_count=Count("entries"),
        last_product_added=Max("entries__added_at"),
    ).order_by("name")
    data = [
        {
            "id": w.id,
            "name": w.name,
            "entry_count": w.entry_count,
            "created_at": w.created_at,
            "last_product_added": w.last_product_added,
        }
        for w in wls
    ]
    return Response(data)


@api_view(["POST"])
def watchlist_create(request):
    """Create a new named watchlist. POST {"name": "My List"}"""
    from marketradar.app.models import Watchlist

    name = (request.data.get("name") or "").strip()
    if not name:
        return Response({"error": "name is required."}, status=status.HTTP_400_BAD_REQUEST)
    wl = Watchlist.objects.create(name=name)
    return Response({"id": wl.id, "name": wl.name, "created_at": wl.created_at}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
def watchlist_delete(request):
    """Delete a watchlist. POST {"watchlist_id": 1}"""
    from marketradar.app.models import Watchlist

    wl_id = request.data.get("watchlist_id")
    if not wl_id:
        return Response({"error": "watchlist_id is required."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        wl = Watchlist.objects.get(pk=wl_id)
    except Watchlist.DoesNotExist:
        return Response({"error": "Watchlist not found."}, status=status.HTTP_404_NOT_FOUND)
    wl.delete()
    return Response({"deleted": True})


# ------------------------------------------------------------------
# Watchlist entries
# ------------------------------------------------------------------

@api_view(["GET"])
def watchlist_list(request):
    """Return all watchlist entries with product details.
    Optional query param: ?watchlist_id=X to filter by watchlist."""
    from marketradar.app.models import WatchlistEntry

    entries = (
        WatchlistEntry.objects
        .select_related("product", "product__platform", "watchlist")
        .order_by("-added_at")
    )

    wl_id = request.query_params.get("watchlist_id")
    if wl_id:
        entries = entries.filter(watchlist_id=wl_id)

    data = []
    for entry in entries:
        p = entry.product
        data.append({
            "id": entry.id,
            "product_id": p.id,
            "watchlist_id": entry.watchlist_id,
            "watchlist_name": entry.watchlist.name if entry.watchlist else None,
            "name": p.name,
            "url": p.url,
            "platform_name": p.platform.name if p.platform else "",
            "price": float(p.price) if p.price is not None else None,
            "currency": p.currency,
            "rating": float(p.rating) if p.rating is not None else None,
            "review_count": p.review_count,
            "thumbnail": (p.extra_data or {}).get("thumbnail", ""),
            "added_at": entry.added_at,
        })

    return Response(data)


@api_view(["POST"])
def watchlist_toggle(request):
    """Add or remove a product from a watchlist.

    POST /api/watchlist/toggle/  {"product_id": 42, "watchlist_id": 1}
    Returns: {"on_watchlist": true/false}
    """
    from marketradar.app.models import Watchlist, WatchlistEntry

    product_id = request.data.get("product_id")
    watchlist_id = request.data.get("watchlist_id")
    if not product_id:
        return Response({"error": "product_id is required."}, status=status.HTTP_400_BAD_REQUEST)
    if not watchlist_id:
        return Response({"error": "watchlist_id is required."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        product = Product.objects.get(pk=product_id)
    except Product.DoesNotExist:
        return Response({"error": "Product not found."}, status=status.HTTP_404_NOT_FOUND)

    try:
        watchlist = Watchlist.objects.get(pk=watchlist_id)
    except Watchlist.DoesNotExist:
        return Response({"error": "Watchlist not found."}, status=status.HTTP_404_NOT_FOUND)

    entry = WatchlistEntry.objects.filter(watchlist=watchlist, product=product).first()
    if entry:
        entry.delete()
        return Response({"on_watchlist": False, "product_id": product.id, "watchlist_id": watchlist.id})
    else:
        WatchlistEntry.objects.create(watchlist=watchlist, product=product)
        return Response({"on_watchlist": True, "product_id": product.id, "watchlist_id": watchlist.id}, status=status.HTTP_201_CREATED)


@api_view(["GET"])
def watchlist_ids(request):
    """Return a set of product IDs on a watchlist (lightweight).
    Optional query params:
      ?watchlist_id=X  — filter by watchlist
      ?product_id=Y    — return which watchlist(s) contain this product
    Without params, returns IDs across all watchlists."""
    from marketradar.app.models import WatchlistEntry

    qs = WatchlistEntry.objects.all()
    wl_id = request.query_params.get("watchlist_id")
    product_id = request.query_params.get("product_id")

    if wl_id:
        qs = qs.filter(watchlist_id=wl_id)
    if product_id:
        qs = qs.filter(product_id=product_id)

    ids = list(qs.values_list("product_id", flat=True))

    # When product_id is given, also return which watchlists contain it
    resp = {"product_ids": ids}
    if product_id:
        resp["watchlist_ids"] = list(qs.values_list("watchlist_id", flat=True))

    return Response(resp)


# ------------------------------------------------------------------
# quick_scrape  (URL + keyword → firecrawl_site, auto-platform)
# ------------------------------------------------------------------

@api_view(["POST"])
def quick_scrape(request):
    """Scrape any URL+keyword via firecrawl_site. Platform is resolved automatically."""
    from urllib.parse import urlparse

    target_url = (request.data.get("target_url") or "").strip()
    query = (request.data.get("query") or "").strip()
    page_limit = request.data.get("page_limit")

    if not target_url or not query:
        return Response(
            {"error": "target_url and query (keyword) are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    parsed = urlparse(target_url)
    if not parsed.netloc:
        return Response(
            {"error": "target_url must be a valid absolute URL."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    domain = parsed.netloc.lower()

    # Auto-find or create platform for this domain
    platform, _created = Platform.objects.get_or_create(
        website_url__icontains=domain,
        defaults={
            "name": domain,
            "website_url": f"{parsed.scheme}://{domain}",
            "scraper_key": "firecrawl_search",
            "is_active": True,
        },
    )

    scraper_key = platform.scraper_key or "firecrawl_search"
    try:
        scraper = registry.get_instance(scraper_key)
    except KeyError:
        return Response(
            {"error": "firecrawl_site scraper is not registered."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    if hasattr(scraper, "set_max_pages") and page_limit:
        try:
            scraper.set_max_pages(page_limit)
        except Exception as exc:
            return Response(
                {"error": f"Invalid page_limit: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    products, report = scraper.run(query, target_url=target_url, platform_id=platform.id)

    sr = ScrapeResult.objects.create(
        platform=platform,
        status="success" if report.success else "failed",
        products_found=report.products_found,
        duration_seconds=report.duration_seconds,
        error_message=report.error_message,
    )

    for p in products:
        if p.raw_item:
            RawScrapeData.objects.create(
                scrape_result=sr,
                external_id=p.external_id,
                raw_data=p.raw_item,
            )

    new_count = 0
    updated_count = 0
    for p in products:
        extra = dict(p.extra_data or {})

        # Preserve existing fields if scrape returned empty values
        new_thumb = extra.get("thumbnail", "")
        existing = Product.objects.filter(
            platform=platform, external_id=p.external_id,
        ).values("extra_data", "seller_name", "rating", "review_count").first()
        if existing and not new_thumb:
            extra["thumbnail"] = (existing.get("extra_data") or {}).get("thumbnail", "")

        seller_value = (p.seller_name or "").strip()
        if not seller_value and existing:
            seller_value = (existing.get("seller_name") or "").strip()

        rating_value = Decimal(str(p.rating)) if p.rating is not None else None
        if rating_value is None and existing:
            rating_value = existing.get("rating")

        review_count_value = p.review_count
        if review_count_value is None and existing:
            review_count_value = existing.get("review_count")

        _obj, created = Product.objects.update_or_create(
            platform=platform,
            external_id=p.external_id,
            defaults={
                "name": (p.name or "")[:500],
                "url": p.url,
                "seller_name": seller_value,
                "price": Decimal(str(p.price)) if p.price is not None else None,
                "currency": p.currency,
                "rating": rating_value,
                "review_count": review_count_value,
                "category": p.category,
                "rank": p.rank,
                "rank_category": p.rank_category,
                "exact_sales": p.exact_sales,
                "min_sales": p.min_sales,
                "estimated_sales": p.estimated_sales,
                "extra_data": extra,
                "last_seen_at": timezone.now(),
            },
        )
        if created:
            new_count += 1
        else:
            updated_count += 1

        # Estimate sales from review data
        est = estimate_sales_for_product(_obj)
        if est is not None:
            _obj.estimated_sales = est
        est_30d = estimate_sales_30d_rolling(_obj)
        if est_30d is not None:
            _obj.estimated_sales_30d = est_30d
        est_combined = estimate_sales_combined(_obj)
        if est_combined is not None:
            _obj.estimated_sales_combined = est_combined
        if any(v is not None for v in (est, est_30d, est_combined)):
            _obj.save(update_fields=["estimated_sales", "estimated_sales_30d", "estimated_sales_combined"])

        # Cross-platform canonical ID assignment
        assign_canonical_id(_obj)

        # KeywordRankSnapshot for quick_scrape
        if query and p.rank is not None:
            KeywordRankSnapshot.objects.create(
                product=_obj,
                scrape_result=sr,
                keyword=query,
                rank=p.rank,
            )

    sr.products_new = new_count
    sr.products_updated = updated_count
    sr.save(update_fields=["products_new", "products_updated"])

    return Response(
        {
            "scrape_result_id": sr.id,
            "platform_id": platform.id,
            "platform_name": platform.name,
            "products_found": report.products_found,
            "products_new": new_count,
            "products_updated": updated_count,
            "duration_seconds": report.duration_seconds,
            "success": report.success,
            "kpis": _standard_platform_kpis(platform),
        },
        status=status.HTTP_201_CREATED,
    )


# ------------------------------------------------------------------
# keyword_rank_history
# ------------------------------------------------------------------

@api_view(["GET"])
def keyword_rank_history(request):
    """Return rank history for a product+keyword combination.

    GET /api/keyword-rank-history/?product_id=42&keyword=LaVita&days=30

    Returns a list of {date, rank} objects sorted oldest→newest.
    """
    from datetime import timedelta, date

    product_id = request.query_params.get("product_id", "").strip()
    keyword = request.query_params.get("keyword", "").strip()
    days_str = request.query_params.get("days", "30")

    if not product_id or not keyword:
        return Response(
            {"error": "product_id and keyword are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        days = int(days_str)
    except ValueError:
        days = 30

    cutoff = timezone.now() - timedelta(days=days)

    snapshots = (
        KeywordRankSnapshot.objects
        .filter(product_id=product_id, keyword__iexact=keyword, captured_at__gte=cutoff)
        .order_by("captured_at")
        .values("rank", "captured_at")
    )

    data = [
        {
            "date": s["captured_at"].strftime("%Y-%m-%d"),
            "rank": s["rank"],
        }
        for s in snapshots
    ]

    return Response(data)


# ── Relevance Test ───────────────────────────────────────────────────

@api_view(["GET"])
def relevance_test(request):
    """Run the relevance scoring test against the defined test products (dry-run).

    GET /api/relevance-test/
    """
    from marketradar.app.relevance import score_product
    from marketradar.app.management.commands.scrape_relevance_test import TEST_PRODUCTS
    from marketradar.app.models import Product

    results = []
    passed = 0
    failed = 0

    for entry in TEST_PRODUCTS:
        name = entry["name"]
        cat = entry.get("cat", "")
        desc = entry.get("desc", "")
        score = score_product(name, cat, desc)
        expect_min = entry.get("expect_min")
        expect_max = entry.get("expect_max")

        ok = True
        if expect_min is not None and score < expect_min:
            ok = False
        if expect_max is not None and score >= expect_max + 1:
            ok = False

        if ok:
            passed += 1
        else:
            failed += 1

        # Look up matching product in DB for thumbnail + URL
        search_keyword = entry.get("db_search_keyword", name)
        db_product = (
            Product.objects.filter(name__icontains=search_keyword)
            .only("name", "url", "extra_data")
            .first()
        )
        thumbnail = ""
        product_url = ""
        db_name = ""
        if db_product:
            thumbnail = (db_product.extra_data or {}).get("thumbnail", "")
            product_url = db_product.url or ""
            db_name = db_product.name

        if score >= 4:
            label_str = "Sehr streng"
        elif score >= 3:
            label_str = "Streng"
        elif score >= 1:
            label_str = "Normal"
        elif score >= 0:
            label_str = "Locker"
        else:
            label_str = "Irrelevant"

        results.append({
            "name": name,
            "category": entry.get("category", ""),
            "score": score,
            "label": label_str,
            "ok": ok,
            "expect_min": expect_min,
            "expect_max": expect_max,
            "thumbnail": thumbnail,
            "url": product_url,
            "db_name": db_name,
        })

    return Response({
        "passed": passed,
        "failed": failed,
        "total": len(results),
        "results": results,
    })


@api_view(["POST"])
def enrich_amazon_descriptions(request):
    """Enrich Amazon products without descriptions by re-fetching via SerpAPI.

    POST /api/enrich-amazon-descriptions/
    Body (optional): {"limit": 10, "force": false}
    Returns: {"updated": N, "failed": N, "total": N, "results": [...]}
    """
    import time
    from marketradar.app.models import Product, Platform
    from marketradar.app.scrapers.amazon import AmazonScraper

    limit = int(request.data.get("limit", 0))
    force = bool(request.data.get("force", False))

    platform = Platform.objects.filter(scraper_key="amazon_de").first()
    if not platform:
        return Response({"error": "No Amazon platform configured."}, status=400)

    qs = Product.objects.filter(platform=platform).exclude(external_id="")
    if not force:
        products = [p for p in qs if not (p.extra_data or {}).get("description")]
    else:
        products = list(qs)

    if limit:
        products = products[:limit]

    total = len(products)
    scraper = AmazonScraper()
    results = []
    updated = 0
    failed = 0

    for p in products:
        asin = p.external_id
        detail = scraper._fetch_product_detail(asin)
        entry = {"asin": asin, "name": p.name[:80], "success": False, "description": ""}
        if detail is None:
            failed += 1
        else:
            changed = False
            extra = dict(p.extra_data or {})
            if detail.get("description"):
                extra["description"] = detail["description"]
                entry["description"] = detail["description"][:120]
                changed = True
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
                entry["success"] = True
        results.append(entry)
        time.sleep(0.5)

    return Response({
        "updated": updated,
        "failed": failed,
        "total": total,
        "results": results,
    })


# ------------------------------------------------------------------
# product_group_profile  (canonical_id-centric product profile)
# ------------------------------------------------------------------

@api_view(["GET"])
def product_groups_list(request):
    """Return a lightweight list of all product groups (one entry per canonical_id).

    GET /api/product-groups/

    Query params:
        search     — filter by base name (case-insensitive contains)
        platform   — filter by platform id
        ordering   — field to sort by (default: -last_seen_at)
        page       — page number (default: 1)
        page_size  — results per page (default: 25)

    Each entry contains:
        canonical_id, base_name, thumbnail, variant_count, platform_count,
        platforms (list of names), price_min, price_max, avg_rating,
        total_reviews, last_seen_at
    """
    from marketradar.app.shared.product_matcher import strip_quantity_from_name
    from marketradar.app.shared.product_matcher import extract_quantity
    import re as _re

    # Matches multi-pack prefix with multiplier > 1, e.g. "3 x 200ml", "6x1l"
    # but NOT "1 x 1,5l" (single unit written as pack notation)
    _REAL_MULTI_RE = _re.compile(
        r"\b([2-9]\d*)\s*x\s*\d+(?:[.,]\d+)?\s*"
        r"(?:ml|l|liter|cl|g|kg|mg|stück|stk|stk\.|st\.|"
        r"kapseln|tabletten|tabs|capsules|tablets|caps|"
        r"sachets?|beutel|portionen|ampullen|flaschen)\b",
        _re.IGNORECASE,
    )

    def _base_sort_key(p):
        """Sort key to identify the base (single-unit) product within a group."""
        qty = extract_quantity(p.name)
        if qty is None:
            return (1, float("inf"))
        normalised_amount, _ = qty
        # Only treat as multi-pack if multiplier is ≥ 2 (not "1 x ...")
        is_multi = bool(_REAL_MULTI_RE.search(p.name))
        return (1 if is_multi else 0, normalised_amount)

    # ── Aggregate all products by canonical_id ───────────────────────
    qs = (
        Product.objects
        .exclude(canonical_id="")
        .select_related("platform", "brand")
        .order_by("canonical_id", "-last_seen_at")
    )

    # Optional platform filter
    platform_filter = request.query_params.get("platform", "").strip()
    if platform_filter:
        try:
            qs = qs.filter(platform_id=int(platform_filter))
        except ValueError:
            pass

    # Optional search filter
    search = request.query_params.get("search", "").strip()
    if search:
        qs = qs.filter(name__icontains=search)

    # Optional relevance_min filter
    rel_min = request.query_params.get("relevance_min", "").strip()
    if rel_min:
        try:
            from marketradar.app.relevance import score_product, MANUAL_RELEVANCE_SCORES
            threshold = int(rel_min)
            matching_ids = [
                p.id for p in Product.objects
                    .filter(canonical_id__in=qs.values_list("canonical_id", flat=True).distinct())
                    .only("id", "name", "category", "manual_relevance", "extra_data", "canonical_id")
                if (MANUAL_RELEVANCE_SCORES.get(p.manual_relevance)
                    if p.manual_relevance
                    else score_product(p.name, p.category or "",
                        (p.extra_data or {}).get("description", ""))) >= threshold
            ]
            # Keep only canonical_ids where at least one product matches
            relevant_cids = set(
                Product.objects.filter(id__in=matching_ids)
                    .values_list("canonical_id", flat=True)
            )
            qs = qs.filter(canonical_id__in=relevant_cids)
        except (ValueError, Exception):
            pass

    # Build groups dict
    groups: dict[str, dict] = {}
    for p in qs:
        cid = p.canonical_id
        if cid not in groups:
            base = strip_quantity_from_name(p.name)
            groups[cid] = {
                "canonical_id": cid,
                "base_name": base.title() if base else p.name,
                "variant_count": 0,
                "platform_ids": set(),
                "platform_names": [],
                "prices": [],
                "ratings": [],
                "review_counts": [],
                "last_seen_at": p.last_seen_at,
                "_products": [],  # collect all products to find base variant
            }
        g = groups[cid]
        g["variant_count"] += 1
        g["_products"].append(p)
        if p.platform_id not in g["platform_ids"]:
            g["platform_ids"].add(p.platform_id)
            g["platform_names"].append(p.platform.name)
        if p.price is not None:
            g["prices"].append(float(p.price))
        if p.rating is not None:
            g["ratings"].append(float(p.rating))
        if p.review_count is not None:
            g["review_counts"].append(p.review_count)

    # Serialize
    items = []
    for g in groups.values():
        prices = g["prices"]
        ratings = g["ratings"]
        # Determine base product (smallest single-unit variant)
        base_p = sorted(g["_products"], key=_base_sort_key)[0]
        thumbnail = (base_p.extra_data or {}).get("thumbnail", "")
        items.append({
            "canonical_id": g["canonical_id"],
            "base_name": g["base_name"],
            "base_product_id": base_p.id,
            "thumbnail": thumbnail,
            "variant_count": g["variant_count"],
            "platform_count": len(g["platform_ids"]),
            "platforms": g["platform_names"],
            "price_min": min(prices) if prices else None,
            "price_max": max(prices) if prices else None,
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "total_reviews": sum(g["review_counts"]) if g["review_counts"] else None,
            "last_seen_at": g["last_seen_at"],
        })

    # Variant-count filter
    variant_min = request.query_params.get("variant_min", "").strip()
    variant_max = request.query_params.get("variant_max", "").strip()
    if variant_min:
        try:
            v = int(variant_min)
            items = [i for i in items if i["variant_count"] >= v]
        except ValueError:
            pass
    if variant_max:
        try:
            v = int(variant_max)
            items = [i for i in items if i["variant_count"] <= v]
        except ValueError:
            pass

    # Ordering
    ordering = request.query_params.get("ordering", "-last_seen_at").strip()
    reverse = ordering.startswith("-")
    order_field = ordering.lstrip("-")
    sortable = {"last_seen_at", "base_name", "variant_count", "platform_count", "avg_rating", "price_min"}
    if order_field in sortable:
        items.sort(key=lambda x: (x[order_field] is None, x[order_field] or ""), reverse=reverse)

    # Pagination
    try:
        page = max(1, int(request.query_params.get("page", 1)))
        page_size = min(100, max(1, int(request.query_params.get("page_size", 25))))
    except ValueError:
        page, page_size = 1, 25

    total = len(items)
    start = (page - 1) * page_size
    end = start + page_size

    return Response({
        "count": total,
        "next": None if end >= total else f"?page={page + 1}&page_size={page_size}",
        "previous": None if page <= 1 else f"?page={page - 1}&page_size={page_size}",
        "results": items[start:end],
    })


@api_view(["GET"])
def product_group_profile(request):
    """Return a unified product profile for all listings sharing one canonical_id.

    GET /api/product-group/?canonical_id=P000001

    Instead of viewing one platform page, this aggregates ALL products
    (across ALL platforms) that have been matched to the same physical
    product.  Size variants (e.g. 200ml / 3x200ml / 6x200ml) are shown
    as individual variant entries under one shared profile.

    Response:
        canonical_id     — the shared product identity key
        base_name        — product name without quantity/size info
        platforms        — list of {id, name} tags  (which shops carry it)
        platform_count   — number of distinct platforms
        variant_count    — number of individual product listings
        variants         — array of per-listing details
        price_range      — {min, max} across all variants
        avg_rating       — average rating across all variants
        total_reviews    — sum of review_count across all variants
    """
    from marketradar.app.shared.product_matcher import (
        strip_quantity_from_name,
        extract_quantity,
        _QUANTITY_RE,
        _MULTI_QUANTITY_RE,
    )
    import re as _re2
    # Multi-pack only when multiplier ≥ 2 (excludes "1 x 1,5l" single-unit notation)
    _REAL_MULTI_RE2 = _re2.compile(
        r"\b([2-9]\d*)\s*x\s*\d+(?:[.,]\d+)?\s*"
        r"(?:ml|l|liter|cl|g|kg|mg|stück|stk|stk\.|st\.|"
        r"kapseln|tabletten|tabs|capsules|tablets|caps|"
        r"sachets?|beutel|portionen|ampullen|flaschen)\b",
        _re2.IGNORECASE,
    )

    canonical_id = request.query_params.get("canonical_id", "").strip()
    if not canonical_id:
        return Response(
            {"error": "canonical_id is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    products_qs = (
        Product.objects
        .filter(canonical_id=canonical_id)
        .select_related("platform", "brand")
        .order_by("platform__name", "name")
    )

    if not products_qs.exists():
        return Response(
            {"error": f"No products found for canonical_id '{canonical_id}'."},
            status=status.HTTP_404_NOT_FOUND,
        )

    # ── Platform tags ────────────────────────────────────────────────
    platforms_seen: dict = {}
    for p in products_qs:
        if p.platform_id not in platforms_seen:
            platforms_seen[p.platform_id] = {
                "id": p.platform_id,
                "name": p.platform.name,
                "scraper_key": p.platform.scraper_key,
            }

    # ── Base name (first product, quantity stripped) ─────────────────
    first = products_qs.first()
    raw_base = strip_quantity_from_name(first.name)
    base_name = raw_base.title() if raw_base else first.name

    # ── Variants ────────────────────────────────────────────────────
    variants = []
    for p in products_qs:
        # Extract human-readable size label from product name
        multi_m = _MULTI_QUANTITY_RE.search(p.name)
        single_m = _QUANTITY_RE.search(p.name)
        if multi_m:
            size_label = multi_m.group(0).strip()
        elif single_m:
            size_label = single_m.group(0).strip()
        else:
            size_label = None

        variants.append({
            "product_id": p.id,
            "external_id": p.external_id,
            "name": p.name,
            "platform_id": p.platform_id,
            "platform_name": p.platform.name,
            "brand_name": p.brand.name if p.brand else "",
            "seller_name": p.seller_name,
            "size": size_label,
            "price": float(p.price) if p.price is not None else None,
            "currency": p.currency,
            "rating": float(p.rating) if p.rating is not None else None,
            "review_count": p.review_count,
            "rank": p.rank,
            "rank_category": p.rank_category,
            "exact_sales": p.exact_sales,
            "min_sales": p.min_sales,
            "estimated_sales_combined": p.estimated_sales_combined,
            "url": p.url,
            "first_seen_at": p.first_seen_at,
            "last_seen_at": p.last_seen_at,
        })

    # ── Determine base product (smallest single unit / lowest quantity) ──
    # Sort variants by normalised quantity to find the "base" (individual) product.
    # A variant with no parseable quantity gets a very large sort key so it falls last.
    def _variant_sort_key(v):
        qty = extract_quantity(v["name"])
        if qty is None:
            return (1, float("inf"))
        normalised_amount, _ = qty
        # Multi-pack only when multiplier ≥ 2 (excludes "1 x 1,5l" single-unit notation)
        is_multi = bool(_REAL_MULTI_RE2.search(v["name"]))
        return (1 if is_multi else 0, normalised_amount)

    sorted_variants = sorted(variants, key=_variant_sort_key)
    base_variant = sorted_variants[0] if sorted_variants else None

    # Attach thumbnail to base_variant from the matching Product's extra_data
    if base_variant:
        bp = products_qs.filter(id=base_variant["product_id"]).first()
        base_variant["thumbnail"] = (bp.extra_data or {}).get("thumbnail", "") if bp else ""

    # ── Aggregate stats ──────────────────────────────────────────────
    prices = [v["price"] for v in variants if v["price"] is not None]
    ratings = [v["rating"] for v in variants if v["rating"] is not None]
    review_counts = [v["review_count"] for v in variants if v["review_count"] is not None]

    return Response({
        "canonical_id": canonical_id,
        "base_name": base_name,
        "base_product": base_variant,
        "platforms": list(platforms_seen.values()),
        "platform_count": len(platforms_seen),
        "variant_count": len(variants),
        "variants": sorted_variants,
        "price_range": {
            "min": min(prices) if prices else None,
            "max": max(prices) if prices else None,
        },
        "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "total_reviews": sum(review_counts) if review_counts else None,
    })


# ------------------------------------------------------------------
# Dashboard widgets
# ------------------------------------------------------------------

@api_view(["GET"])
def dashboard_new_competitors(request):
    """Return products first seen in the last N days that pass the relevance threshold.

    GET /api/dashboard/new-competitors/?days=7&limit=10&relevance_min=4
    """
    from datetime import timedelta
    from django.utils import timezone
    from marketradar.app.models import Product
    from marketradar.app.relevance import effective_score

    days         = int(request.query_params.get("days", 3))
    limit        = int(request.query_params.get("limit", 10))
    rel_min      = int(request.query_params.get("relevance_min", 4))
    cutoff       = timezone.now() - timedelta(days=days)

    qs = (
        Product.objects
        .order_by("-first_seen_at")
        .select_related("platform")
    )

    results = []
    for p in qs:
        if p.first_seen_at < cutoff:
            break
        if effective_score(p) < rel_min:
            continue
        results.append({
            "id": p.id,
            "name": p.name,
            "url": p.url,
            "platform": p.platform.name if p.platform else "",
            "price": float(p.price) if p.price is not None else None,
            "rating": float(p.rating) if p.rating is not None else None,
            "thumbnail": (p.extra_data or {}).get("thumbnail", ""),
            "relevance_score": effective_score(p),
            "first_seen_at": p.first_seen_at,
        })
        if len(results) >= limit:
            break

    return Response({"count": len(results), "days": days, "results": results})


@api_view(["GET"])
def dashboard_rank_movers(request):
    """Return product+keyword pairs with the biggest rank change in the last N days.

    GET /api/dashboard/rank-movers/?days=7&limit=10&relevance_min=1
    Returns biggest climbers/fallers per same keyword history.
    """
    from datetime import timedelta
    from marketradar.app.models import KeywordRankSnapshot
    from marketradar.app.relevance import effective_score

    days     = int(request.query_params.get("days", 7))
    limit    = int(request.query_params.get("limit", 5))   # per direction
    rel_min  = int(request.query_params.get("relevance_min", 1))
    min_delta = int(request.query_params.get("min_delta", 5))  # min rank change to show
    cutoff   = timezone.now() - timedelta(days=days)

    snaps = (
        KeywordRankSnapshot.objects
        .filter(captured_at__gte=cutoff)
        .select_related("product", "product__platform")
        .order_by("product_id", "keyword", "captured_at")
    )

    climbers, fallers = [], []

    def _row(product, keyword, rank_previous, rank_now, rank_delta):
        return {
            "id": product.id,
            "name": product.name,
            "url": product.url,
            "platform": product.platform.name if product.platform else "",
            "keyword": keyword,
            "rank": rank_now,
            "rank_previous": rank_previous,
            "rank_delta": rank_delta,
            "thumbnail": (product.extra_data or {}).get("thumbnail", ""),
            "relevance_score": effective_score(product),
        }

    pair_bounds: dict[tuple[int, str], dict] = {}
    for snap in snaps:
        key = (snap.product_id, snap.keyword)
        row = pair_bounds.get(key)
        if row is None:
            pair_bounds[key] = {
                "product": snap.product,
                "keyword": snap.keyword,
                "first_rank": snap.rank,
                "last_rank": snap.rank,
            }
            continue
        row["last_rank"] = snap.rank

    for row in pair_bounds.values():
        product = row["product"]
        if effective_score(product) < rel_min:
            continue
        rank_previous = row["first_rank"]
        rank_now = row["last_rank"]
        rank_delta = rank_now - rank_previous
        if abs(rank_delta) < min_delta:
            continue
        item = _row(product, row["keyword"], rank_previous, rank_now, rank_delta)
        if rank_delta < 0:
            climbers.append(item)
        elif rank_delta > 0:
            fallers.append(item)

    climbers.sort(key=lambda x: x["rank_delta"])
    fallers.sort(key=lambda x: x["rank_delta"], reverse=True)

    return Response({
        "climbers": climbers[:limit],
        "fallers": fallers[:limit],
        "days": days,
    })


@api_view(["GET"])
def dashboard_price_movers(request):
    """Return products with the biggest price change in the last N days.

    GET /api/dashboard/price-movers/?days=7&limit=10&relevance_min=1
    Comparison is always within the same product record, therefore on the same platform.
    """
    from datetime import timedelta
    from django.utils import timezone
    from marketradar.app.models import ProductSnapshot
    from marketradar.app.relevance import effective_score

    days    = int(request.query_params.get("days", 7))
    limit   = int(request.query_params.get("limit", 5))
    rel_min = int(request.query_params.get("relevance_min", 1))
    min_pct = float(request.query_params.get("min_pct", 15.0))  # min % change to show
    cutoff  = timezone.now() - timedelta(days=days)

    snaps = (
        ProductSnapshot.objects
        .filter(
            scrape_result__isnull=False,
            captured_at__gte=cutoff,
            price__isnull=False,
            product__isnull=False,
        )
        .select_related("product", "product__platform")
        .order_by("-captured_at")
    )

    seen: set = set()
    increases, decreases = [], []

    def _row(snap, prev_price, delta, pct):
        p = snap.product
        return {
            "id": p.id,
            "name": p.name,
            "url": p.url,
            "platform": p.platform.name if p.platform else "",
            "price": float(snap.price) if snap.price is not None else None,
            "price_previous": float(prev_price) if prev_price is not None else None,
            "price_delta": float(delta) if delta is not None else None,
            "price_delta_pct": round(float(pct), 1) if pct is not None else None,
            "thumbnail": (p.extra_data or {}).get("thumbnail", ""),
            "relevance_score": effective_score(p),
        }

    for snap in snaps:
        pid = snap.product_id
        if pid in seen:
            continue
        if effective_score(snap.product) < rel_min:
            continue

        prev = (
            ProductSnapshot.objects
            .filter(
                product_id=pid,
                scrape_result__isnull=False,
                captured_at__lt=snap.captured_at,
            )
            .exclude(price__isnull=True)
            .order_by("-captured_at")
            .first()
        )
        if not prev:
            continue
        if snap.price is None or prev.price is None or snap.price == prev.price:
            continue

        delta = snap.price - prev.price
        if prev.price == 0:
            continue
        pct = abs(float(delta) / float(prev.price) * 100)
        if pct < min_pct:
            continue

        seen.add(pid)

        if delta > 0:
            if len(increases) < limit:
                increases.append(_row(snap, prev.price, delta, (float(delta) / float(prev.price) * 100)))
        elif delta < 0:
            if len(decreases) < limit:
                decreases.append(_row(snap, prev.price, delta, (float(delta) / float(prev.price) * 100)))
        if len(increases) >= limit and len(decreases) >= limit:
            break

    increases.sort(key=lambda x: x["price_delta"], reverse=True)
    decreases.sort(key=lambda x: x["price_delta"])

    return Response({"increases": increases, "decreases": decreases, "days": days})


# ------------------------------------------------------------------
# Potential matches  (cross-platform products that SHOULD share canonical_id)
# ------------------------------------------------------------------

@api_view(["GET"])
def potential_matches(request):
    """Find product pairs across platforms that look like the same product
    but currently have different canonical_ids.

    GET /api/potential-matches/?min_score=0.50

    Returns sorted list of {score, name_sim, product_a, product_b} dicts.
    """
    from collections import defaultdict
    from marketradar.app.shared.product_matcher import (
        compute_match_score,
        _score_name,
        _get_brand_name,
        normalize_brand,
        strip_quantity_from_name,
    )

    min_score = float(request.query_params.get("min_score", "0.50"))

    products = list(
        Product.objects.select_related("brand", "platform").all()
    )

    # Pre-compute brand + name words for fast filtering
    product_info = {}
    for p in products:
        brand = normalize_brand(_get_brand_name(p)).lower()
        core = strip_quantity_from_name(p.name)
        words = set(core.split()) if core else set()
        product_info[p.id] = (brand, words)

    by_platform = defaultdict(list)
    for p in products:
        by_platform[p.platform.name if p.platform else "?"].append(p)

    pairs = []
    platform_names = sorted(by_platform.keys())

    for i, plat_a in enumerate(platform_names):
        for plat_b in platform_names[i + 1:]:
            prods_a = by_platform[plat_a]
            prods_b = by_platform[plat_b]

            for pa in prods_a:
                brand_a, words_a = product_info[pa.id]
                for pb in prods_b:
                    brand_b, words_b = product_info[pb.id]

                    # Quick pre-filter 1: brands must overlap
                    if brand_a and brand_b:
                        if brand_a != brand_b:
                            if brand_a not in brand_b and brand_b not in brand_a:
                                continue

                    # Quick pre-filter 2: at least 1 shared significant word
                    if words_a and words_b:
                        shared = words_a & words_b
                        if not any(len(w) >= 4 for w in shared):
                            continue

                    score = compute_match_score(pa, pb)
                    if score >= min_score:
                        same_group = (
                            (pa.canonical_id == pb.canonical_id)
                            if (pa.canonical_id and pb.canonical_id)
                            else False
                        )
                        if not same_group:
                            name_sim = round(_score_name(pa.name, pb.name), 2)
                            pairs.append({
                                "score": score,
                                "name_sim": name_sim,
                                "product_a": {
                                    "id": pa.id,
                                    "name": pa.name,
                                    "canonical_id": pa.canonical_id or "—",
                                    "platform": plat_a,
                                    "thumbnail": (pa.extra_data or {}).get("thumbnail", ""),
                                    "price": float(pa.price) if pa.price else None,
                                },
                                "product_b": {
                                    "id": pb.id,
                                    "name": pb.name,
                                    "canonical_id": pb.canonical_id or "—",
                                    "platform": plat_b,
                                    "thumbnail": (pb.extra_data or {}).get("thumbnail", ""),
                                    "price": float(pb.price) if pb.price else None,
                                },
                            })

    pairs.sort(key=lambda x: x["score"], reverse=True)

    return Response({
        "count": len(pairs),
        "results": pairs[:100],
    })


@api_view(["POST"])
def merge_canonical_ids(request):
    """Merge two products into the same canonical_id group.

    POST /api/merge-canonical-ids/
    Body: { "product_a_id": 123, "product_b_id": 456 }

    Logic:
        - If one product has a canonical_id and the other doesn't → use the existing one
        - If both have canonical_ids → merge all products with the higher P-number
          into the lower P-number group
        - If neither has a canonical_id → generate a new one for both
    """
    import re as _re
    from marketradar.app.shared.product_matcher import _next_p_id

    a_id = request.data.get("product_a_id")
    b_id = request.data.get("product_b_id")

    if not a_id or not b_id:
        return Response({"error": "product_a_id and product_b_id required"}, status=400)

    try:
        pa = Product.objects.get(id=a_id)
        pb = Product.objects.get(id=b_id)
    except Product.DoesNotExist:
        return Response({"error": "Product not found"}, status=404)

    cid_a = pa.canonical_id or ""
    cid_b = pb.canonical_id or ""

    if cid_a and cid_b:
        # Both have canonical_ids → merge into the LOWER P-number
        try:
            num_a = int(cid_a[1:]) if _re.match(r"^P\d+$", cid_a) else 999999
            num_b = int(cid_b[1:]) if _re.match(r"^P\d+$", cid_b) else 999999
        except ValueError:
            num_a, num_b = 0, 1

        if num_a <= num_b:
            winner, loser = cid_a, cid_b
        else:
            winner, loser = cid_b, cid_a

        # Merge all products with the loser canonical_id into the winner
        merged = Product.objects.filter(canonical_id=loser).update(canonical_id=winner)
        canonical_id = winner
    elif cid_a:
        pb.canonical_id = cid_a
        pb.save(update_fields=["canonical_id"])
        canonical_id = cid_a
        merged = 1
    elif cid_b:
        pa.canonical_id = cid_b
        pa.save(update_fields=["canonical_id"])
        canonical_id = cid_b
        merged = 1
    else:
        # Neither has a canonical_id → generate a new one
        canonical_id = _next_p_id()
        pa.canonical_id = canonical_id
        pa.save(update_fields=["canonical_id"])
        pb.canonical_id = canonical_id
        pb.save(update_fields=["canonical_id"])
        merged = 2

    return Response({
        "status": "ok",
        "canonical_id": canonical_id,
        "merged_count": merged,
        "product_a": {"id": pa.id, "name": pa.name[:60]},
        "product_b": {"id": pb.id, "name": pb.name[:60]},
    })
