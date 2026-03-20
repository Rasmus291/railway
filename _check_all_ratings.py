import django, os
os.environ['DJANGO_SETTINGS_MODULE'] = 'marketradar.settings'
django.setup()

from marketradar.app.models import Product
from django.db.models import Count, Q

# Per-platform breakdown
platforms = (
    Product.objects
    .values('platform__name')
    .annotate(
        total=Count('id'),
        with_rating=Count('id', filter=Q(rating__isnull=False)),
        without_rating=Count('id', filter=Q(rating__isnull=True)),
    )
    .order_by('platform__name')
)

print(f"{'Platform':<30} {'Total':>6} {'With Rating':>12} {'Without Rating':>15}")
print("-" * 65)
for p in platforms:
    print(f"{p['platform__name']:<30} {p['total']:>6} {p['with_rating']:>12} {p['without_rating']:>15}")

print()

# Show some products WITH rating to verify display
print("=== Products WITH rating (sample) ===")
for p in Product.objects.exclude(rating__isnull=True).select_related('platform')[:10]:
    print(f"  [{p.platform.name}] {p.name[:50]} | rating={p.rating} | reviews={p.review_count}")

print()

# Show some products WITHOUT rating
print("=== Products WITHOUT rating (sample) ===")
for p in Product.objects.filter(rating__isnull=True).select_related('platform')[:10]:
    src = (p.extra_data or {}).get('source', '?')
    print(f"  [{p.platform.name}] {p.name[:50]} | source={src}")
