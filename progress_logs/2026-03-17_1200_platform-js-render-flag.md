# 2026-03-17_1200 — Platform JS-Render Flag (needs_js_render)

## Goal
Firecrawl actions (wait + scroll) nur für Plattformen aktivieren die eine JavaScript-SPA
haben (wie dm.de), statt global für alle Plattformen — spart Credits und verhindert
unnötige Verlangsamung für statische Seiten.

## Änderungen

### 1. `marketradar/app/models/platform.py`
Neues Feld `needs_js_render`:
```python
needs_js_render = models.BooleanField(
    default=False,
    help_text="Enable for JS-heavy SPAs (e.g. dm.de). Uses ~5x more Firecrawl credits.",
)
```

### 2. `marketradar/app/migrations/0013_platform_needs_js_render.py`
Neue Migration (auto-generiert):
```
+ Add field needs_js_render to platform
```

### 3. `marketradar/app/scrapers/firecrawl_search.py`
- `_scrape_with_retry()` bekommt neuen Parameter `use_js: bool = False`
- Wenn `use_js=True`: actions (wait 3000ms + scroll 500px) werden hinzugefügt
- Neuer Helfer `_platform_needs_js_render(platform_id)` — liest DB-Flag
- `scrape()` ruft `_platform_needs_js_render()` einmal auf, gibt `use_js` weiter
- Alle Aufrufe von `_scrape_with_retry()` übergeben `use_js=use_js`

## DB-Konfiguration
```
DM - Drogeriemarkt → needs_js_render = True   (gesetzt)
Alle anderen Plattformen → needs_js_render = False (Standard)
```

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
Migration 0013_platform_needs_js_render  →  OK
dm.needs_js_render = True  →  bestätigt
```

## Status
DONE

## Next Steps
- Scrape für dm.de anstoßen und prüfen ob products_found > 0
- Bei weiteren JS-SPAs (Rossmann, REWE): `needs_js_render=True` per Admin oder direkt in DB setzen
- Sichtbar im Django Admin unter Platforms
