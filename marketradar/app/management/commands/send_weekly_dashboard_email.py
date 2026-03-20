from __future__ import annotations

import base64
from datetime import timedelta
from html import escape as html_escape
import json
from urllib import error as urlerror
from urllib import request as urlrequest

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from marketradar.app.models import KeywordRankSnapshot, Product, ProductSnapshot
from marketradar.app.relevance import effective_score


class Command(BaseCommand):
    help = "Send weekly dashboard widgets via SMTP or Resend API (new competitors, rank movers, price movers)."

    def add_arguments(self, parser):
        parser.add_argument("--to", default="", help="Comma-separated recipients")
        parser.add_argument("--days", type=int, default=0, help="Legacy global lookback override in days (0 = use widget defaults)")
        parser.add_argument("--limit", type=int, default=0, help="Legacy global limit override (0 = use widget defaults)")
        parser.add_argument("--relevance-min", type=int, default=0, help="Legacy global relevance override (0 = use widget defaults)")
        parser.add_argument("--new-days", type=int, default=3, help="New competitors lookback days (dashboard default: 3)")
        parser.add_argument("--new-limit", type=int, default=10, help="New competitors max items (dashboard default: 10)")
        parser.add_argument("--new-relevance-min", type=int, default=4, help="New competitors minimum relevance (dashboard default: 4)")
        parser.add_argument("--rank-days", type=int, default=7, help="Rank movers lookback days (dashboard default: 7)")
        parser.add_argument("--rank-limit", type=int, default=5, help="Rank movers max items per direction (dashboard default: 5)")
        parser.add_argument("--rank-relevance-min", type=int, default=1, help="Rank movers minimum relevance (dashboard default: 1)")
        parser.add_argument("--rank-min-delta", type=int, default=5, help="Minimum absolute rank delta")
        parser.add_argument("--price-days", type=int, default=7, help="Price movers lookback days (dashboard default: 7)")
        parser.add_argument("--price-limit", type=int, default=5, help="Price movers max items per direction (dashboard default: 5)")
        parser.add_argument("--price-relevance-min", type=int, default=1, help="Price movers minimum relevance (dashboard default: 1)")
        parser.add_argument("--price-min-pct", type=float, default=15.0, help="Minimum absolute price change in %")
        parser.add_argument(
            "--delivery",
            choices=["smtp", "resend"],
            default="",
            help="Delivery backend override (default from EMAIL_DELIVERY_MODE).",
        )
        parser.add_argument("--dry-run", action="store_true", help="Render output without sending")

    def handle(self, *args, **options):
        recipients = self._resolve_recipients(options["to"])
        if not recipients:
            raise CommandError("No recipients configured. Set WEEKLY_DASHBOARD_EMAIL_TO or pass --to.")

        legacy_days = int(options["days"])
        legacy_limit = int(options["limit"])
        legacy_relevance_min = int(options["relevance_min"])

        new_days = max(1, legacy_days if legacy_days > 0 else int(options["new_days"]))
        rank_days = max(1, legacy_days if legacy_days > 0 else int(options["rank_days"]))
        price_days = max(1, legacy_days if legacy_days > 0 else int(options["price_days"]))

        new_limit = max(1, legacy_limit if legacy_limit > 0 else int(options["new_limit"]))
        rank_limit = max(1, legacy_limit if legacy_limit > 0 else int(options["rank_limit"]))
        price_limit = max(1, legacy_limit if legacy_limit > 0 else int(options["price_limit"]))

        new_relevance_min = legacy_relevance_min if legacy_relevance_min > 0 else int(options["new_relevance_min"])
        rank_relevance_min = legacy_relevance_min if legacy_relevance_min > 0 else int(options["rank_relevance_min"])
        price_relevance_min = legacy_relevance_min if legacy_relevance_min > 0 else int(options["price_relevance_min"])
        rank_min_delta = max(1, int(options["rank_min_delta"]))
        price_min_pct = float(options["price_min_pct"])
        display_days = max(new_days, rank_days, price_days)

        data = self._collect_dashboard_data(
            new_days=new_days,
            new_limit=new_limit,
            new_relevance_min=new_relevance_min,
            rank_days=rank_days,
            rank_limit=rank_limit,
            rank_relevance_min=rank_relevance_min,
            rank_min_delta=rank_min_delta,
            price_days=price_days,
            price_limit=price_limit,
            price_relevance_min=price_relevance_min,
            price_min_pct=price_min_pct,
        )

        subject = f"MarketRadar Weekly Dashboard – {timezone.now():%Y-%m-%d}"
        text_body = self._render_text(data, display_days)
        html_body = self._render_html(data, display_days)
        delivery_mode = (options["delivery"] or getattr(settings, "EMAIL_DELIVERY_MODE", "smtp")).strip().lower()

        if options["dry_run"]:
            self.stdout.write(self.style.SUCCESS("Dry run successful. No email sent."))
            self.stdout.write(f"Delivery mode: {delivery_mode}")
            self.stdout.write(f"Recipients: {', '.join(recipients)}")
            self.stdout.write(
                f"Widget params: new(days={new_days},limit={new_limit},rel>={new_relevance_min}), "
                f"rank(days={rank_days},limit={rank_limit},rel>={rank_relevance_min},min_delta={rank_min_delta}), "
                f"price(days={price_days},limit={price_limit},rel>={price_relevance_min},min_pct={price_min_pct})"
            )
            self.stdout.write(text_body)
            return

        if delivery_mode == "resend":
            self._send_via_resend(
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                recipients=recipients,
            )
        else:
            message = EmailMultiAlternatives(
                subject=subject,
                body=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=recipients,
            )
            message.attach_alternative(html_body, "text/html")
            message.send(fail_silently=False)

        self.stdout.write(self.style.SUCCESS("Weekly dashboard email sent."))
        self.stdout.write(f"Delivery mode: {delivery_mode}")
        self.stdout.write(f"Recipients: {', '.join(recipients)}")

    def _resolve_recipients(self, cli_to: str) -> list[str]:
        if cli_to.strip():
            return [addr.strip() for addr in cli_to.split(",") if addr.strip()]
        return list(getattr(settings, "WEEKLY_DASHBOARD_EMAIL_TO", []))

    def _get_product_image_url(self, product) -> str:
        """Extract a best-effort product image URL from known extra_data fields."""
        if not hasattr(product, "extra_data") or not product.extra_data:
            return ""

        data = product.extra_data
        thumbnail = data.get("thumbnail")
        if isinstance(thumbnail, str) and thumbnail.strip():
            return thumbnail.strip()

        image = data.get("image")
        if isinstance(image, str) and image.strip():
            return image.strip()

        images = data.get("images")
        if isinstance(images, list):
            for candidate in images:
                if isinstance(candidate, str) and candidate.strip():
                    return candidate.strip()

        return ""

    def _inline_image_src(self, image_url: str) -> str:
        image_url = (image_url or "").strip()
        if not image_url:
            return ""
        if image_url.startswith("//"):
            image_url = f"https:{image_url}"
        if not image_url.startswith(("http://", "https://")):
            return ""

        req = urlrequest.Request(
            image_url,
            headers={
                "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                "User-Agent": "marketradar/1.0",
            },
        )
        try:
            with urlrequest.urlopen(req, timeout=10) as resp:
                content_type = (resp.headers.get("Content-Type") or "image/jpeg").split(";")[0].strip()
                payload = resp.read(1024 * 1024)
                if not payload:
                    return ""
                b64 = base64.b64encode(payload).decode("ascii")
                return f"data:{content_type};base64,{b64}"
        except Exception:
            return ""

    def _collect_dashboard_data(
        self,
        *,
        new_days: int,
        new_limit: int,
        new_relevance_min: int,
        rank_days: int,
        rank_limit: int,
        rank_relevance_min: int,
        rank_min_delta: int,
        price_days: int,
        price_limit: int,
        price_relevance_min: int,
        price_min_pct: float,
    ) -> dict:
        new_cutoff = timezone.now() - timedelta(days=new_days)
        rank_cutoff = timezone.now() - timedelta(days=rank_days)
        price_cutoff = timezone.now() - timedelta(days=price_days)

        new_competitors = []
        for product in Product.objects.order_by("-first_seen_at").select_related("platform"):
            if product.first_seen_at < new_cutoff:
                break
            score = effective_score(product)
            if score < new_relevance_min:
                continue
            new_competitors.append(
                {
                    "id": product.id,
                    "name": product.name,
                    "platform": product.platform.name if product.platform else "",
                    "price": float(product.price) if product.price is not None else None,
                    "relevance_score": score,
                    "image_url": self._get_product_image_url(product),
                }
            )
            if len(new_competitors) >= new_limit:
                break

        snaps = (
            KeywordRankSnapshot.objects.filter(captured_at__gte=rank_cutoff)
            .select_related("product", "product__platform")
            .order_by("product_id", "keyword", "captured_at")
        )

        pair_bounds: dict[tuple[int, str], dict] = {}
        for snap in snaps:
            key = (snap.product_id, snap.keyword)
            bounds = pair_bounds.get(key)
            if bounds is None:
                pair_bounds[key] = {
                    "product": snap.product,
                    "keyword": snap.keyword,
                    "first_rank": snap.rank,
                    "last_rank": snap.rank,
                }
                continue
            bounds["last_rank"] = snap.rank

        rank_climbers: list[dict] = []
        rank_fallers: list[dict] = []
        for row in pair_bounds.values():
            product = row["product"]
            if effective_score(product) < rank_relevance_min:
                continue
            rank_previous = row["first_rank"]
            rank_now = row["last_rank"]
            rank_delta = rank_now - rank_previous
            if abs(rank_delta) < rank_min_delta:
                continue
            item = {
                "id": product.id,
                "name": product.name,
                "platform": product.platform.name if product.platform else "",
                "keyword": row["keyword"],
                "rank_previous": rank_previous,
                "rank": rank_now,
                "rank_delta": rank_delta,
                "image_url": self._get_product_image_url(product),
            }
            if rank_delta < 0:
                rank_climbers.append(item)
            elif rank_delta > 0:
                rank_fallers.append(item)

        rank_climbers.sort(key=lambda item: item["rank_delta"])
        rank_fallers.sort(key=lambda item: item["rank_delta"], reverse=True)

        price_increases: list[dict] = []
        price_decreases: list[dict] = []
        seen_products: set[int] = set()

        price_snaps = (
            ProductSnapshot.objects.filter(
                scrape_result__isnull=False,
                captured_at__gte=price_cutoff,
                price__isnull=False,
                product__isnull=False,
            )
            .select_related("product", "product__platform")
            .order_by("-captured_at")
        )

        for snap in price_snaps:
            product_id = snap.product_id
            if product_id in seen_products:
                continue

            product = snap.product
            if effective_score(product) < price_relevance_min:
                continue

            previous = (
                ProductSnapshot.objects.filter(
                    product_id=product_id,
                    scrape_result__isnull=False,
                    captured_at__lt=snap.captured_at,
                )
                .exclude(price__isnull=True)
                .order_by("-captured_at")
                .first()
            )
            if not previous:
                continue

            if snap.price is None or previous.price is None or snap.price == previous.price:
                continue
            if previous.price == 0:
                continue

            delta = snap.price - previous.price
            pct_abs = abs(float(delta) / float(previous.price) * 100)
            if pct_abs < price_min_pct:
                continue

            seen_products.add(product_id)
            item = {
                "id": product.id,
                "name": product.name,
                "platform": product.platform.name if product.platform else "",
                "price_previous": float(previous.price),
                "price": float(snap.price),
                "price_delta": float(delta),
                "price_delta_pct": round(float(delta) / float(previous.price) * 100, 1),
                "image_url": self._get_product_image_url(product),
            }

            if delta > 0 and len(price_increases) < price_limit:
                price_increases.append(item)
            elif delta < 0 and len(price_decreases) < price_limit:
                price_decreases.append(item)

            if len(price_increases) >= price_limit and len(price_decreases) >= price_limit:
                break

        price_increases.sort(key=lambda item: item["price_delta"], reverse=True)
        price_decreases.sort(key=lambda item: item["price_delta"])

        return {
            "new_competitors": new_competitors,
            "rank_climbers": rank_climbers[:rank_limit],
            "rank_fallers": rank_fallers[:rank_limit],
            "price_increases": price_increases,
            "price_decreases": price_decreases,
        }

    def _render_text(self, data: dict, days: int) -> str:
        lines: list[str] = [
            f"MarketRadar Weekly Dashboard ({days} days)",
            "",
            "1) New competitors",
        ]

        if data["new_competitors"]:
            for item in data["new_competitors"]:
                lines.append(
                    f"- {item['name']} [{item['platform']}] | price={item['price']} | relevance={item['relevance_score']}"
                )
        else:
            lines.append("- No entries")

        lines.append("")
        lines.append("2) Rank movers (climbers)")
        if data["rank_climbers"]:
            for item in data["rank_climbers"]:
                lines.append(
                    f"- {item['name']} [{item['platform']}] kw='{item['keyword']}' {item['rank_previous']} -> {item['rank']} (Δ {item['rank_delta']})"
                )
        else:
            lines.append("- No entries")

        lines.append("")
        lines.append("3) Rank movers (fallers)")
        if data["rank_fallers"]:
            for item in data["rank_fallers"]:
                lines.append(
                    f"- {item['name']} [{item['platform']}] kw='{item['keyword']}' {item['rank_previous']} -> {item['rank']} (Δ +{item['rank_delta']})"
                )
        else:
            lines.append("- No entries")

        lines.append("")
        lines.append("4) Price movers (increases)")
        if data["price_increases"]:
            for item in data["price_increases"]:
                lines.append(
                    f"- {item['name']} [{item['platform']}] {item['price_previous']} -> {item['price']} ({item['price_delta_pct']}%)"
                )
        else:
            lines.append("- No entries")

        lines.append("")
        lines.append("5) Price movers (decreases)")
        if data["price_decreases"]:
            for item in data["price_decreases"]:
                lines.append(
                    f"- {item['name']} [{item['platform']}] {item['price_previous']} -> {item['price']} ({item['price_delta_pct']}%)"
                )
        else:
            lines.append("- No entries")

        return "\n".join(lines)

    def _render_html(self, data: dict, days: int) -> str:
        base_url = getattr(settings, "MARKETRADAR_BASE_URL", "http://localhost:8000").rstrip("/")

        def _item_box(title: str, subtitle: str = "", subtitle_color: str = "#6b7280", image_url: str = "") -> str:
            safe_title = html_escape(str(title))
            safe_subtitle = html_escape(str(subtitle)) if subtitle else ""
            safe_subtitle_color = html_escape(str(subtitle_color), quote=True)
            inline_image = self._inline_image_src(image_url)

            image_html = ""
            if inline_image:
                image_html = (
                    "<tr><td style='padding:10px 14px 0 14px;'>"
                    f"<img src='{html_escape(inline_image, quote=True)}' alt='Product' style='width:72px;height:72px;object-fit:contain;display:block;border-radius:4px;border:1px solid #e5ecf5;background:#ffffff;'/>"
                    "</td></tr>"
                )

            subtitle_html = (
                f"<div style='margin-top:4px;color:{safe_subtitle_color};font-size:13px;line-height:1.4;'>{safe_subtitle}</div>"
                if safe_subtitle
                else ""
            )

            return (
                f"<tr><td style='padding:{'10px' if image_html else '12px'} 14px;border-bottom:1px solid #e5ecf5;'>"
                f"{('<table role=\"presentation\" width=\"100%\" cellspacing=\"0\" cellpadding=\"0\" border=\"0\" style=\"border-collapse:collapse;\">' + image_html + '</table>') if image_html else ''}"
                f"<div style='font-size:15px;line-height:1.4;color:#0f2d52;font-weight:600;margin-top:{'8px' if image_html else '0px'};'>{safe_title}</div>"
                f"{subtitle_html}</td></tr>"
            )

        new_items = data["new_competitors"][:8]
        if new_items:
            new_rows = "".join(
                _item_box(
                    title=f"📦 {item['name']} [{item['platform']}]",
                    subtitle=f"Preis: {item['price']}  |  Relevanz: {item['relevance_score']}",
                    image_url=item.get("image_url", ""),
                )
                for item in new_items
            )
        else:
            new_rows = _item_box("Keine Einträge")

        rank_items = (
            [("▲ AUFSTEIGER", item, "#15803d") for item in data["rank_climbers"][:5]]
            + [("▼ ABSTEIGER", item, "#dc2626") for item in data["rank_fallers"][:5]]
        )
        if rank_items:
            rank_rows = "".join(
                _item_box(
                    title=f"{label} — {item['name']} [{item['platform']}]",
                    subtitle=f"Keyword: {item['keyword']}  |  {item['rank_previous']} → {item['rank']} (Δ {item['rank_delta']:+d})",
                    subtitle_color=color,
                    image_url=item.get("image_url", ""),
                )
                for label, item, color in rank_items
            )
        else:
            rank_rows = _item_box("Keine Einträge")

        price_items = (
            [("▲ TEURER GEWORDEN", item, "#b91c1c") for item in data["price_increases"][:5]]
            + [("▼ GÜNSTIGER GEWORDEN", item, "#15803d") for item in data["price_decreases"][:5]]
        )
        if price_items:
            price_rows = "".join(
                _item_box(
                    title=f"{label} — {item['name']} [{item['platform']}]",
                    subtitle=f"{item['price_previous']} € → {item['price']} € ({item['price_delta_pct']}%)",
                    subtitle_color=color,
                    image_url=item.get("image_url", ""),
                )
                for label, item, color in price_items
            )
        else:
            price_rows = _item_box("Keine Einträge")

        return f"""
<html>
  <body style="margin:0;padding:14px;background:#f3f6fb;font-family:Arial,Helvetica,sans-serif;color:#1f2937;">
    <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;">
      <tr>
        <td align="center" style="padding:0;">
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:1600px;border-collapse:separate;border-spacing:0;">
            <tr>
              <td style="padding:0 12px 16px 12px;">
                <div style="font-size:40px;line-height:1.15;font-weight:800;color:#0b2e4d;letter-spacing:-0.5px;">MarketRadar Weekly Dashboard ({days} Tage)</div>
              </td>
            </tr>

            <tr>
              <td style="padding:0 12px;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:separate;border-spacing:16px 0;">
                  <tr>
                    <td width="33.33%" valign="top" style="background:#ffffff;border:1px solid #d8e2ec;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.08);">
                      <div style="padding:16px 18px;background:#0b4f7d;color:#ffffff;font-size:28px;font-weight:700;letter-spacing:0.3px;">📋 Neue Konkurrenten</div>
                      <div style="max-height:500px;overflow-y:auto;">
                        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;">{new_rows}</table>
                      </div>
                    </td>

                    <td width="33.33%" valign="top" style="background:#ffffff;border:1px solid #d8e2ec;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.08);">
                      <div style="padding:16px 18px;background:#1f66c2;color:#ffffff;font-size:28px;font-weight:700;letter-spacing:0.3px;">📈 Rank-Bewegungen</div>
                      <div style="max-height:500px;overflow-y:auto;">
                        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;">{rank_rows}</table>
                      </div>
                    </td>

                    <td width="33.33%" valign="top" style="background:#ffffff;border:1px solid #d8e2ec;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,0.08);">
                      <div style="padding:16px 18px;background:#b95f08;color:#ffffff;font-size:28px;font-weight:700;letter-spacing:0.3px;">💰 Preis-Änderungen</div>
                      <div style="max-height:500px;overflow-y:auto;">
                        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;">{price_rows}</table>
                      </div>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>

            <tr>
              <td style="padding:16px 12px 0 12px;">
                <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;">
                  <tr>
                    <td align="center" style="padding:0;">
                      <a href="{html_escape(base_url + '/', quote=True)}" style="display:inline-block;padding:12px 28px;background:#1f66c2;color:#ffffff;text-decoration:none;border-radius:6px;font-size:15px;font-weight:600;border:none;cursor:pointer;">Zur Demo öffnen →</a>
                    </td>
                  </tr>
                </table>
              </td>
            </tr>
          </table>
        </td>
      </tr>
    </table>
  </body>
</html>
""".strip()

    def _send_via_resend(self, *, subject: str, text_body: str, html_body: str, recipients: list[str]) -> None:
        api_key = getattr(settings, "RESEND_API_KEY", "")
        api_url = getattr(settings, "RESEND_API_URL", "https://api.resend.com/emails")
        if not api_key:
            raise CommandError("RESEND_API_KEY is missing. Set it in environment to use --delivery resend.")

        payload = {
            "from": settings.DEFAULT_FROM_EMAIL,
            "to": recipients,
            "subject": subject,
            "text": text_body,
            "html": html_body,
        }

        req = urlrequest.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "marketradar/1.0",
            },
            method="POST",
        )

        try:
            with urlrequest.urlopen(req, timeout=30) as resp:
                if resp.status not in (200, 201, 202):
                    body = resp.read().decode("utf-8", errors="replace")
                    raise CommandError(f"Resend API returned HTTP {resp.status}: {body}")
        except urlerror.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise CommandError(f"Resend API HTTPError {exc.code}: {body}") from exc
        except urlerror.URLError as exc:
            raise CommandError(f"Resend API connection error: {exc}") from exc
