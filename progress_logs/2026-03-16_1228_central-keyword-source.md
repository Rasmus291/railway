# Progress Log – 2026-03-16_1228 – Zentrale Keyword-Quelle

## Goal
- Doppelte Keyword-Pflege zwischen UI (`keywords`-Seite) und Filter-Logik entfernen.
- Eine gemeinsame Quelle für Monitoring-/Suchkeywords einführen.

## Files Touched
- `marketradar/app/shared/keywords.py` – **NEU**: zentrale Monitoring-Keywords
- `marketradar/app/views/pages.py` – `KEYWORD_LIST` entfernt, Import der zentralen Keywords
- `marketradar/app/shared/lavita_filter.py` – `SEARCH_KEYWORDS` auf zentrale Quelle umgestellt

## Änderungen
1. Neue Shared-Konfiguration erstellt:
   - `MONITORING_KEYWORDS` in `shared/keywords.py` als zentrale, immutable Tuple-Quelle.
2. UI-Kontext vereinheitlicht:
   - `keywords()`-View nutzt jetzt `MONITORING_KEYWORDS` für `keyword_groups`.
3. Filter-Logik vereinheitlicht:
   - `SEARCH_KEYWORDS` bleibt als Symbol erhalten, zeigt jetzt auf `MONITORING_KEYWORDS`.
   - Dadurch keine doppelte Pflege mehr, bestehende Regex-/Filterlogik bleibt unverändert.

## Verification
- Pylance/Editor Errors geprüft für geänderte Dateien: **keine Fehler**.
- `manage.py check` ausgeführt, aktuell mit bestehendem Import-Problem außerhalb dieses Changes:
  - `ImportError: cannot import name 'product_explorer' from marketradar.app.views.pages`

## Status
- DONE (Scope erfüllt: zentrale Keyword-Quelle + Umstellung UI/Filter)

## Next Steps
- Optional: offenen `product_explorer`-Import in URL/View-Auflösung bereinigen (separater Fix).
- Optional: zentrale Keywords später nach Settings/Admin verlagern, falls Business-User Pflege benötigen.
