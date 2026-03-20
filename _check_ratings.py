"""Check if DocMorris HTML contains rating data."""
import os
import re

from dotenv import load_dotenv
load_dotenv(override=True)

import requests

key = os.getenv("FIRECRAWL_API_KEY", "")
url = "https://www.docmorris.de/search?query=vitamin+d"
payload = {
    "url": url,
    "formats": ["markdown", "html"],
    "actions": [
        {"type": "wait", "milliseconds": 3000},
        {"type": "scroll", "direction": "down", "amount": 500},
    ],
}
r = requests.post(
    "https://api.firecrawl.dev/v1/scrape",
    json=payload,
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    timeout=90,
)
data = r.json()["data"]
html = data.get("html", "")
print(f"HTML length: {len(html)} chars")

# Save HTML for inspection
with open("_docmorris_html.txt", "w", encoding="utf-8") as f:
    f.write(html)

# Search for rating patterns
patterns = {
    "ratingValue": r'ratingValue',
    "aggregateRating": r'aggregateRating',
    "star-rating": r'star[-_]?rating',
    "aria-label-rating": r'aria-label="[^"]*(?:rating|stern|star|bewertung)[^"]*"',
    "data-score": r'data-(?:score|rating|stars)',
    "reviewCount": r'reviewCount',
    "class-rating": r'class="[^"]*rating[^"]*"',
}
for name, pat in patterns.items():
    matches = re.findall(pat, html, re.IGNORECASE)
    print(f"{name}: {len(matches)} matches")
    for m in matches[:3]:
        print(f"  {m[:120]}")

# Look for structured data (JSON-LD)
ld_matches = re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html, re.DOTALL | re.IGNORECASE)
print(f"\nJSON-LD blocks: {len(ld_matches)}")
for i, block in enumerate(ld_matches):
    print(f"  Block {i}: {block[:300]}")
