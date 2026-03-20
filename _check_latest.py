"""Check latest scrape results for Shop Apotheke."""
import os, sys, django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "marketradar.settings")
sys.path.insert(0, os.path.dirname(__file__))
django.setup()

from marketradar.app.models import ScrapeResult, Product

# Latest scrape results
print("=== Latest Shop Apotheke scrapes ===")
for sr in ScrapeResult.objects.filter(platform__name__icontains='shop').order_by('-scraped_at')[:5]:
    print(f"  ID={sr.id} at={sr.scraped_at} found={sr.products_found} status={sr.status}")

# Latest products
print("\n=== Latest Shop Apotheke products ===")
products = Product.objects.filter(platform__name__icontains='shop apotheke').order_by('-id')[:20]
total = products.count()
with_r = sum(1 for p in products if p.rating is not None)
with_p = sum(1 for p in products if p.price is not None)
print(f"Last 20 products: {with_r}/{total} with rating, {with_p}/{total} with price")
for p in products:
    src = (p.extra_data or {}).get('source', '?')
    print(f"  id={p.id} r={str(p.rating or ''):>4s} p={str(p.price or ''):>6s} src={src:10s} {p.name[:45]}")
