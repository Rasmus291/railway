import os; os.environ.setdefault('DJANGO_SETTINGS_MODULE','marketradar.settings')
import django; django.setup()
from marketradar.app.models import Product, ProductSnapshot, Platform

p = Platform.objects.get(scraper_key='otto_de')

# Stats
all_prods = list(Product.objects.filter(platform=p))
print(f'Total Otto products: {len(all_prods)}')

# Check snapshots with/without data
snaps_with_price = 0
snaps_with_thumb = 0
snaps_with_review = 0
snaps_total = 0

for prod in all_prods:
    snap = ProductSnapshot.objects.filter(product=prod).order_by('-captured_at').first()
    if snap:
        snaps_total += 1
        if snap.price is not None:
            snaps_with_price += 1
        if snap.review_count is not None:
            snaps_with_review += 1
    extra = prod.extra_data or {}
    if extra.get('thumbnail'):
        snaps_with_thumb += 1

print(f'With price: {snaps_with_price}/{snaps_total}')
print(f'With review_count: {snaps_with_review}/{snaps_total}')
print(f'With thumbnail: {snaps_with_thumb}/{len(all_prods)}')

# Show 5 products WITH price
print('\n--- Mit Preis (Beispiele) ---')
count = 0
for prod in all_prods:
    snap = ProductSnapshot.objects.filter(product=prod).order_by('-captured_at').first()
    if snap and snap.price is not None:
        extra = prod.extra_data or {}
        print(f'  name="{prod.name[:60]}"')
        print(f'    price={snap.price} review_count={snap.review_count} rating={snap.rating}')
        print(f'    thumbnail={extra.get("thumbnail", "")[:60] or "EMPTY"}')
        print(f'    url={prod.url[:60] if prod.url else "NONE"}')
        count += 1
        if count >= 5:
            break
