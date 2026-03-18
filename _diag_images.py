import django, os, json
os.environ['DJANGO_SETTINGS_MODULE'] = 'marketradar.settings'
django.setup()
from marketradar.app.models import Product, ScrapeResult

# Check Otto raw data for image urls
otto_product = Product.objects.filter(platform__name__icontains="otto").first()
if otto_product:
    print("=== Otto Product extra_data ===")
    print(json.dumps(otto_product.extra_data, indent=2, ensure_ascii=False)[:2000])
    
    # Check raw_item stored somewhere - maybe in ProductSnapshot
    from marketradar.app.models import ProductSnapshot
    snap = ProductSnapshot.objects.filter(product=otto_product).order_by('-captured_at').first()
    if snap:
        print("\n=== Latest snapshot raw_data ===")
        print(json.dumps(snap.raw_data or {}, indent=2, ensure_ascii=False)[:3000] if hasattr(snap, 'raw_data') else "No raw_data attr")
    
    print("\n=== Otto Product extra_data ===")
    print(json.dumps(otto_product.extra_data, indent=2, ensure_ascii=False)[:2000])
else:
    print("Keine Otto Produkte gefunden")

# Check eBay
ebay_product = Product.objects.filter(platform__name__icontains="ebay").first()
print(f"\n=== eBay Produkte: {Product.objects.filter(platform__name__icontains='ebay').count()} ===")
if ebay_product:
    print(f"Thumbnail: {(ebay_product.extra_data or {}).get('thumbnail', 'LEER')}")

# Check all platforms
from collections import Counter
platforms = Counter()
for p in Product.objects.select_related('platform').all():
    platforms[p.platform.name] += 1
print("\n=== Plattformen ===")
for name, count in platforms.most_common():
    print(f"  {name}: {count}")
