# 2026-03-17_1215 — Auto-Detection SPA JS Rendering

## Goal
Neue Plattformen automatisch als SPA erkennen: Wenn ein Scrape 0 Produkte ohne JS liefert,
wird einmal mit JS-Rendering re-tried. Bei Erfolg → needs_js_render=True dauerhaft gesetzt.

## Logik (vollständiger Flow für neue Plattformen)

```
Neuer Scrape für unbekannte Website:

1. Versuche alle _SEARCH_PATTERNS ohne JS (1 Credit/Seite)
   → Falls Produkte gefunden: fertig, Pattern gespeichert

2. Alle Patterns liefern 0 Produkte:
   → "Static scraping found 0 products — retrying with JS rendering"
   → Versuche alle Patterns nochmal MIT JS (5 Credits/Seite)
   
3. JS-Pattern findet Produkte:
   → Pattern gespeichert (search_url_pattern)
   → needs_js_render=True gesetzt ("Auto-detected SPA")
   → Nächste Scrapes: direkt mit JS, korrektem Pattern → optimal

4. Auch JS findet nichts:
   → "No working search pattern found (tried with and without JS)"
   → return []
```

**Erste Entdeckung:** max. (len(PATTERNS)×1 + len(PATTERNS)×5) ≈ 48 Credits  
**Folgescrapes:** 5 Credits/Seite (JS) oder 1 Credit/Seite (static), korrekt gesetzt

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py`

## Changes

### In `scrape()` — nach Pattern-Discovery-Loop:
```python
if not search_url:
    # ── Auto-detect JS SPA ──────────────────
    if not use_js and platform_id:
        for pattern in _SEARCH_PATTERNS:
            items = _scrape_with_retry(app, url, retries=1, use_js=True)
            if items:
                search_url = pattern
                use_js = True
                self._save_pattern(platform_id, pattern)
                self._enable_js_render(platform_id)  # ← neu
                break

if not search_url:
    return []  # Nichts gefunden
```

### Neuer Helfer `_enable_js_render()`:
```python
@staticmethod
def _enable_js_render(platform_id):
    Platform.objects.filter(pk=platform_id).update(needs_js_render=True)
    logger.info("Auto-detected SPA: set needs_js_render=True for platform %s", platform_id)
```

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
Module import OK  →  _enable_js_render und _platform_needs_js_render vorhanden
```

## Status
DONE

## Next Steps
- Neue non-dm Plattform hinzufügen und scrapen → sollte auto-detected werden
- dm.de braucht keinen Test mehr (needs_js_render bereits True)
