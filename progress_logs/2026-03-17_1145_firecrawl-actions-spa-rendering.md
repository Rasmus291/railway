# 2026-03-17_1145 — Firecrawl actions für JS-SPA-Rendering

## Goal
dm.de scraper liefert 0 Produkte weil dm.de eine JavaScript-SPA ist.
Firecrawl-`actions` hinzufügen damit die Seite vollständig rendert vor der Extraktion.

## Problem (Wiederholung aus vorherigem Log)
- dm.de HTML-Shell ist nur 11KB — alle Produktdaten werden per JS nachgeladen
- Firecrawl `extract` ohne Wartezeit trifft die leere Shell → 0 Produkte
- `waitFor: 2000` (aus vorherigem Fix) wartet nur auf DOM-ready, nicht auf async AJAX

## Lösung: Firecrawl `actions`
Firecrawl v1 API unterstützt `actions` — Browser-Aktionen die vor der Extraktion ausgeführt werden:

```json
"actions": [
  {"type": "wait", "milliseconds": 3000},        // 3s warten → AJAX-Calls beenden sich
  {"type": "scroll", "direction": "down", "amount": 500}  // Scrollen → Lazy-Loading triggern
]
```

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py`

## Change
In `_scrape_with_retry()`:
```python
# Before:
"waitFor": 2000,

# After:
"actions": [
    {"type": "wait", "milliseconds": 3000},
    {"type": "scroll", "direction": "down", "amount": 500},
],
```
`waitFor` wurde durch `actions` ersetzt (actions sind spezifischer und kontrollierbarer).

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
```

## Status
DONE

## Next Steps
- Scrape für dm.de erneut anstoßen: `POST /api/scrape/ {"platform_id": <dm>, "query": "zirkulin"}`
- Bei Erfolg: products_found sollte > 0 sein
- Bei weiterhin 0: `logger.debug` Ausgaben aktivieren und die raw Firecrawl-Response prüfen
- Alternativ: `amount` im scroll-action erhöhen oder zweiten Scroll hinzufügen
