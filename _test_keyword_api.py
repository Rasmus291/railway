"""Test keyword API endpoint."""
import requests

r = requests.get(
    "http://127.0.0.1:8000/api/products/",
    params={"search_exact": "vitamin d", "platform": "10", "page_size": "100"},
    timeout=10,
)
print(f"Status: {r.status_code}")
data = r.json()
if isinstance(data, dict) and "results" in data:
    print(f"Results: {len(data['results'])}")
    for p in data["results"][:3]:
        print(f"  {p.get('name', '?')[:50]}")
elif isinstance(data, dict) and "detail" in data:
    print(f"Error: {data['detail']}")
else:
    print(f"Response: {str(data)[:500]}")
