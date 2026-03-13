# 2026-03-13 1300 — Fix: Amazon Scrape findet keine Produkte

## Goal
Diagnose und Fix warum der Amazon-Scraper keine Produkte für "vitaminsaft" findet.

## Root Cause
Zwei Probleme identifiziert:

1. **`load_dotenv()` ohne `override=True`**: Wenn die Umgebungsvariable `SERPAPI_KEY` bereits im Prozess existiert (z.B. alter leerer Key oder abgelaufener Key), überschreibt `load_dotenv()` diese standardmäßig NICHT mit dem Wert aus `.env`. Der Server nutzte dadurch einen abgelaufenen Key.

2. **Fehlende Fehleranzeige**: Die API-Response bei `/api/scrape/` enthielt kein `errors`-Feld. Wenn der Scrape fehlschlug, zeigte das Frontend "0 Produkte gefunden" ohne Hinweis auf die eigentliche Ursache (SerpApi-Quota erschöpft).

## Files Touched
- `marketradar/settings.py` — `load_dotenv(..., override=True)`
- `marketradar/app/views/api.py` — `errors`-Feld zur API-Response hinzugefügt
- `marketradar/app/templates/app/scrape.html` — Fehler-Anzeige im Frontend

## Steps
1. SerpApi direkt getestet → HTTP 429 "Your account has run out of searches" (alter Key)
2. Neuer Key in `.env` eingetragen, direkte Tests erfolgreich (60 Ergebnisse)
3. Server-API weiterhin fehlgeschlagen → `load_dotenv` lädt `.env` nicht über bestehende Env-Vars
4. Fix: `override=True` in `load_dotenv()`
5. Fix: `errors`-Feld in API-Response hinzugefügt
6. Fix: Frontend zeigt Fehler jetzt rot an statt "0 Produkte gefunden"
7. Server neugestartet → 53 Produkte erfolgreich gefunden

## Verification
```
POST /api/scrape/ → 201 CREATED
products_found: 53
products_new: 53
success: true
```

## Status: DONE

## Next Steps
- Bei Scrape-Fehlern: Fehlermeldung im Frontend prüfen (jetzt sichtbar)
- SerpApi-Credits im Auge behalten
