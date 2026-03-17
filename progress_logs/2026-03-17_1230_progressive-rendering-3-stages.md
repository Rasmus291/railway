# 2026-03-17_1230 — 3-stufige Progressive Rendering Discovery

## Goal
Zwischen statischem Scraping und vollem JS-Rendering eine Zwischenstufe einbauen:
`waitFor 3s` ohne Scroll-Action — für SPAs die keine Lazy-Loading brauchen.

## 3 Rendering-Stufen (Kosten aufsteigend)

| Stufe | Params | Credits | Für |
|-------|--------|---------|-----|
| 1 Static | — | 1 | Alle normalen Seiten (Amazon, eBay) |
| 2 Wait | waitFor: 3000 | ~3 | SPAs die Daten beim Load fetchen (leichte SPAs) |
| 3 Full JS | actions: [wait, scroll] | ~5 | SPAs mit Lazy-Loading (dm.de) |

## Auto-Discovery Ablauf (neue Plattformen)

```
Neue Plattform, kein gespeichertes Pattern:

1. Stufe 1 (statisch): Alle 8 Patterns probieren
   → Treffer: Pattern + static gespeichert (1 Credit/Seite danach)

2. Stufe 2 (waitFor): Alle 8 Patterns probieren
   → Treffer: Pattern gespeichert, needs_js_render=True gesetzt (~3 Credits danach)

3. Stufe 3 (Full JS + scroll): Alle 8 Patterns probieren
   → Treffer: Pattern gespeichert, needs_js_render=True gesetzt (~5 Credits danach)

4. Kein Treffer: "No working search pattern found (tried all 3 stages)"
   → return []
```

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py`

## Changes

### `_scrape_with_retry(… use_wait: bool = False)`
Neuer optionaler Parameter:
```python
elif use_wait:
    params["waitFor"] = 3000
```

### `scrape()` — Auto-Discovery loop ist jetzt 2-stufig:
```python
for stage, _use_wait, _use_js in [
    (2, True, False),   # waitFor only
    (3, False, True),   # waitFor + scroll actions
]:
    ...
    items = _scrape_with_retry(app, url, retries=1, use_js=_use_js, use_wait=_use_wait)
```

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
_scrape_with_retry signature:
  (app, url, retries=None, use_js=False, use_wait=False) -> list[dict]  ← korrekt
```

## Status
DONE

## Credit-Worst-Case für neue unbekannte SPA
Stufe 1: 8×1 = 8 Credits  
Stufe 2: 8×3 = 24 Credits  
Stufe 3: 8×5 = 40 Credits  
**Max: 72 Credits** (nur wenn alle Patterns in allen 3 Stufen scheitern)  
**Typisch: 1-13 Credits** (Abbruch beim ersten Treffer)
