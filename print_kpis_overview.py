"""Print all standard KPIs to the console."""
import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "marketradar.settings")

import django
django.setup()

from marketradar.app.models import Product, Platform, ScrapeResult
from django.db.models import Avg, Count, Min, Max

print("=" * 60)
print("STANDARD-KPIs (werden bei jedem Scrape erhoben)")
print("=" * 60)

print()
print("--- PRO PRODUKT gescrapte Felder (auf jeder Website) ---")
fields = [
    ("name",          "Produktname"),
    ("price",         "Preis"),
    ("currency",      "Waehrung"),
    ("rating",        "Bewertung (z.B. 4.5)"),
    ("review_count",  "Anzahl Bewertungen"),
    ("rank",          "Position/Rang im Suchergebnis"),
    ("rank_category", "Rang-Kategorie (z.B. Amazon BSR)"),
    ("category",      "Produktkategorie/Snippet"),
    ("url",           "Produkt-URL"),
    ("external_id",   "Externe ID (ASIN, product_id etc.)"),
]
for field, desc in fields:
    print(f"  {field:<18} -> {desc}")

print()
print("--- AGGREGIERTE KPIs (berechnet aus obigen Feldern) ---")
agg = Product.objects.aggregate(
    total_products=Count("id"),
    avg_price=Avg("price"),
    min_price=Min("price"),
    max_price=Max("price"),
    avg_rating=Avg("rating"),
)
total = agg["total_products"]
ap = f'{float(agg["avg_price"]):.2f} EUR' if agg["avg_price"] else "–"
mnp = f'{float(agg["min_price"]):.2f} EUR' if agg["min_price"] else "–"
mxp = f'{float(agg["max_price"]):.2f} EUR' if agg["max_price"] else "–"
ar = f'{float(agg["avg_rating"]):.1f} / 5' if agg["avg_rating"] else "–"
platforms_active = Platform.objects.filter(is_active=True).count()
scrapes_total = ScrapeResult.objects.count()

print(f"  Produkte gesamt:      {total}")
print(f"  Ø Preis:              {ap}")
print(f"  Min Preis:            {mnp}")
print(f"  Max Preis:            {mxp}")
print(f"  Ø Bewertung:          {ar}")
print(f"  Aktive Plattformen:   {platforms_active}")
print(f"  Scrape-Laeufe gesamt: {scrapes_total}")

print()
print("--- PRO PLATTFORM (Vergleichs-KPIs) ---")
rows = (
    Platform.objects.filter(is_active=True)
    .annotate(
        product_count=Count("products"),
        avg_price=Avg("products__price"),
        avg_rating=Avg("products__rating"),
    )
    .values("name", "product_count", "avg_price", "avg_rating")
)
if rows:
    for r in rows:
        p = f'{float(r["avg_price"]):.2f} EUR' if r["avg_price"] else "–"
        rt = f'{float(r["avg_rating"]):.1f}' if r["avg_rating"] else "–"
        print(f'  {r["name"]:<30} Produkte: {r["product_count"]:>4}  Ø Preis: {p:>12}  Ø Rating: {rt}')
else:
    print("  (keine Plattformen vorhanden)")

print()
print("=" * 60)
