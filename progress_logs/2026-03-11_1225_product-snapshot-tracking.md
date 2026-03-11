# Progress Log – 2026-03-11 12:25 – ProductSnapshot + Änderungs-Tracking

## Goal
Historische Daten (Preis, Rank, Rating) pro Produkt pro Scrape tracken.
Neue und geänderte Produkte visuell kennzeichnen (Badges, Deltas).

## Files Touched
- `models/product_snapshot.py` — **NEU**: `ProductSnapshot` Modell mit Change-Deltas
- `models/__init__.py` — Export `ProductSnapshot`
- `serializers/product_snapshot.py` — **NEU**: `ProductSnapshotSerializer`
- `serializers/product.py` — Erweitert um `is_new`, `price_change`, `rank_change`
- `serializers/__init__.py` — Export `ProductSnapshotSerializer`
- `views/viewsets.py` — **NEU**: `ProductSnapshotViewSet` mit `recent_changes` Action
- `views/__init__.py` — Export `ProductSnapshotViewSet`
- `views/api.py` — Stage 3 in `trigger_scrape` + `trigger_scrape_async`: Snapshot pro Produkt
- `admin/__init__.py` — `ProductSnapshotAdmin` registriert
- `app/urls.py` — Router: `product-snapshots/` Endpoint
- `templates/app/products.html` — Badges (NEU, Preis↑/↓, Rank↑/↓), Verkäufer-Spalte, Status-Filter
- `migrations/0002_product_snapshot.py` — Migration erstellt + angewendet

## Steps
1. `ProductSnapshot` Modell designt mit: product FK, scrape_result FK, alle tracked Felder, Change-Deltas (price_delta, rank_delta, rating_changed), `is_new` Flag
2. `create_from_scrape()` Klassenmethode: vergleicht mit vorherigem Snapshot, berechnet Deltas
3. Migration `0002_product_snapshot` erstellt und angewendet
4. Scrape-Pipeline erweitert: nach jedem `update_or_create` wird `ProductSnapshot.create_from_scrape()` aufgerufen (beide Endpoints: sync + async)
5. `ProductSerializer` erweitert: `is_new` (letzte 7 Tage), `price_change`, `rank_change` als SerializerMethodFields
6. `ProductSnapshotViewSet` erstellt mit `recent_changes` Action (filtert auf Snapshots mit Änderungen)
7. Admin, URLs, __init__.py aktualisiert
8. UI-Update: Badges (NEU grün, Preis↑ rot, Preis↓ grün, Rank↑ grün, Rank↓ rot), Preis-Deltas inline, Verkäufer-Spalte, Status-Filter
9. Baseline-Snapshots für alle 891 bestehenden Produkte erstellt (`is_new=True`)

## Commands Run + Outputs
```
python manage.py makemigrations app --name product_snapshot → 0002_product_snapshot.py
python manage.py migrate                                   → OK
python manage.py shell → 891 Baseline-Snapshots erstellt
```

## Verification
- Server läuft ohne Fehler (auto-reload nach jeder Änderung OK)
- 891 ProductSnapshots in DB (alle `is_new=True` als Baseline)
- API: `/api/product-snapshots/` Endpoint verfügbar
- API: `/api/product-snapshots/recent_changes/` Action verfügbar
- API: `/api/products/` liefert `is_new`, `price_change`, `rank_change` pro Produkt

## Status: DONE

## Wie es funktioniert
1. **Erster Scrape** eines Produkts → Snapshot mit `is_new=True`, keine Deltas
2. **Folgende Scrapes** → Snapshot vergleicht Preis/Rank/Rating mit dem letzten Snapshot:
   - Preis geändert → `price_changed=True`, `price_delta` berechnet (z.B. +2.50 oder -1.30)
   - Rank geändert → `rank_changed=True`, `rank_delta` berechnet (negativ = besser)
   - Rating geändert → `rating_changed=True`
3. **UI** zeigt Badges: "NEU" (grün), "Preis ↑" (rot), "Preis ↓" (grün), "Rank ↑/↓"
4. **Filter** "Nur Neue" und "Preis geändert" in der Produkt-Tabelle

## Next Steps
- Nächsten Scrape ausführen → Änderungen werden automatisch erkannt und angezeigt
- Dashboard-Widget "Letzte Änderungen" hinzufügen
- E-Mail-Report mit Zusammenfassung der Änderungen
