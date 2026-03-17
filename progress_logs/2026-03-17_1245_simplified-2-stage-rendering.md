# 2026-03-17_1245 — Simplified 2-Stage Rendering (removed redundant middle stage)

## Goal
Stufe 2 (waitFor only) entfernt, da sie gleich viel kostet wie Stufe 3 (Full JS).
Klares 2-Stufen-Modell: Static → Full JS.

## Finales Rendering-Modell

| Stufe | Modus | Credits | Wann |
|-------|-------|---------|------|
| 1 | Static (kein Browser) | 1 | Standardfall (Amazon, eBay, Google) |
| 2 | Full JS: waitFor 3s + scroll | ~5 | SPAs (dm.de etc.) |

Neue Plattformen werden automatisch konfiguriert:
- Stufe 1 schlägt fehl → Stufe 2 retry → bei Erfolg: needs_js_render=True gesetzt

## Files Touched
- `marketradar/app/scrapers/firecrawl_search.py`

## Changes
- `use_wait` Parameter und `elif use_wait`-Block aus `_scrape_with_retry()` entfernt
- Auto-Discovery reduziert auf einfache 1-Runde JS-retry
- Kommentare vereinfacht

## Verification
```
python manage.py check  →  System check identified no issues (0 silenced).
```

## Status
DONE
