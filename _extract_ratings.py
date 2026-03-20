"""Extract ratings from DocMorris HTML aria-labels."""
import re

with open("_docmorris_html.txt", "r", encoding="utf-8") as f:
    html = f.read()

# Extract "4.79 von 5 Sternen (156 Bewertungen)"
pattern = r'aria-label="(\d+[.,]\d+)\s+von\s+5\s+Sternen\s+\((\d+)\s+Bewertungen?\)"'
matches = re.findall(pattern, html)
print(f"Ratings found: {len(matches)}")
for rating, count in matches[:20]:
    print(f"  Rating: {rating} Reviews: {count}")

# Also check context around first match to see how to link to product
idx = html.find('aria-label="4.79 von 5 Sternen')
if idx > 0:
    print(f"\nContext around first rating (chars {idx-300} to {idx+200}):")
    print(html[max(0, idx-300):idx+200])
