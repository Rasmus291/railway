import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'marketradar.settings')
django.setup()
from marketradar.app.models import Product

wolz = Product.objects.filter(name__icontains='wolz')
print(f'Treffer: {wolz.count()}')
print()
for p in wolz:
    plat = p.platform.name if p.platform else '?'
    print(f'ID={p.id} | Platform={p.platform_id} ({plat}) | ExtID={p.external_id}')
    print(f'  Name: {p.name[:100]}')
    print(f'  Price: {p.price} | Seller: {p.seller_name}')
    print(f'  URL: {(p.url or "")[:100]}')
    print(f'  first_seen: {p.first_seen_at} | last_seen: {p.last_seen_at}')
    print(f'  canonical_id: {p.canonical_id}')
    print()
