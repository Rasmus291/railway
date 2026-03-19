from __future__ import annotations

from datetime import timedelta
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
        parser.add_argument("--days", type=int, default=7, help="Lookback window in days")
        parser.add_argument("--limit", type=int, default=5, help="Max items per section")
        parser.add_argument("--relevance-min", type=int, default=1, help="Minimum relevance score")
        parser.add_argument("--rank-min-delta", type=int, default=5, help="Minimum absolute rank delta")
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

        days = max(1, int(options["days"]))
        limit = max(1, int(options["limit"]))
        relevance_min = int(options["relevance_min"])
        rank_min_delta = max(1, int(options["rank_min_delta"]))
        price_min_pct = float(options["price_min_pct"])

        data = self._collect_dashboard_data(
            days=days,
            limit=limit,
            relevance_min=relevance_min,
            rank_min_delta=rank_min_delta,
            price_min_pct=price_min_pct,
        )

        subject = f"MarketRadar Weekly Dashboard – {timezone.now():%Y-%m-%d}"
        text_body = self._render_text(data, days)
        html_body = self._render_html(data, days)
        delivery_mode = (options["delivery"] or getattr(settings, "EMAIL_DELIVERY_MODE", "smtp")).strip().lower()

        if options["dry_run"]:
            self.stdout.write(self.style.SUCCESS("Dry run successful. No email sent."))
            self.stdout.write(f"Delivery mode: {delivery_mode}")
            self.stdout.write(f"Recipients: {', '.join(recipients)}")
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
        """Extract product image URL from extra_data thumbnail field if available."""
        if hasattr(product, 'extra_data') and product.extra_data:
            return product.extra_data.get('thumbnail', '')
        return ''

    def _collect_dashboard_data(
        self,
        *,
        days: int,
        limit: int,
        relevance_min: int,
        rank_min_delta: int,
        price_min_pct: float,
    ) -> dict:
        cutoff = timezone.now() - timedelta(days=days)

        new_competitors = []
        for product in Product.objects.order_by("-first_seen_at").select_related("platform"):
            if product.first_seen_at < cutoff:
                break
            score = effective_score(product)
            if score < relevance_min:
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
            if len(new_competitors) >= limit:
                break

        snaps = (
            KeywordRankSnapshot.objects.filter(captured_at__gte=cutoff)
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
            if effective_score(product) < relevance_min:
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
                captured_at__gte=cutoff,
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
            if effective_score(product) < relevance_min:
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

            if delta > 0 and len(price_increases) < limit:
                price_increases.append(item)
            elif delta < 0 and len(price_decreases) < limit:
                price_decreases.append(item)

            if len(price_increases) >= limit and len(price_decreases) >= limit:
                break

        price_increases.sort(key=lambda item: item["price_delta"], reverse=True)
        price_decreases.sort(key=lambda item: item["price_delta"])

        return {
            "new_competitors": new_competitors,
            "rank_climbers": rank_climbers[:limit],
            "rank_fallers": rank_fallers[:limit],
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
        base_url = getattr(settings, 'MARKETRADAR_BASE_URL', 'http://localhost:8000').rstrip('/')
        
        def _item_box(title: str, subtitle: str = "", subtitle_color: str = "#6b7280", image_url: str = "") -> str:
            image_html = ""
            if image_url:
                image_html = f"""<tr><td style='padding:10px 14px 0 14px;'><img src='{image_url}' alt='Product' style='max-width:100%;height:auto;display:block;border-radius:4px;max-height:120px;'/></td></tr>"""
            
            subtitle_html = (
                f"<div style='margin-top:4px;color:{subtitle_color};font-size:13px;line-height:1.4;'>{subtitle}</div>"
                if subtitle
                else ""
            )
            return f"""<tr><td style='padding:{"10px" if image_html else "12px"} 14px;border-bottom:1px solid #e5ecf5;'>{("<table role='presentation' width='100%' cellspacing='0' cellpadding='0' border='0' style='border-collapse:collapse;'>" + image_html + "</table>") if image_html else ""}<div style='font-size:15px;line-height:1.4;color:#0f2d52;font-weight:600;margin-top:{"8px" if image_html else "0px"};'>{title}</div>{subtitle_html}</td></tr>"""

        new_items = data["new_competitors"][:8]
        if new_items:
            new_rows = "".join(
                _item_box(
                    title=f"📦 {item['name']} [{item['platform']}]",
                    subtitle=f"Preis: {item['price']}  |  Relevanz: {item['relevance_score']}",
                    image_url=item.get('image_url', ''),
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
                    image_url=item.get('image_url', ''),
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
                    image_url=item.get('image_url', ''),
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
                      <a href="{base_url}/" style="display:inline-block;padding:12px 28px;background:#1f66c2;color:#ffffff;text-decoration:none;border-radius:6px;font-size:15px;font-weight:600;border:none;cursor:pointer;">Zur Demo öffnen →</a>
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
