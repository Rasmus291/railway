# Varianten-Filter Buttons im Product Explorer

**Datum:** 2026-03-20

## Änderungen

### 1. API – `product_groups_list` (api.py)
- Neue Query-Parameter `variant_min` und `variant_max` hinzugefügt
- `variant_min=1&variant_max=1` → nur Gruppen mit genau 1 Variante
- `variant_min=2` → nur Gruppen mit 2+ Varianten
- Filter wird nach Gruppierung, aber vor Sortierung/Paginierung angewandt

### 2. Frontend – Product Explorer (product_explorer.html)
- 3 neue Filter-Buttons neben den bestehenden Filtern:
  - **Alle** – zeigt alle Produktgruppen (Standard)
  - **1 Variante** – zeigt nur Gruppen mit genau 1 erfassten Variante
  - **2+ Varianten** – zeigt Gruppen mit 2 oder mehr Varianten
- Orange-aktiv-Styling passend zum bestehenden Design
- Filter-Zustand wird in `sessionStorage` und URL-Parameter (`variants`) gespeichert
- Beim Zurücknavigieren wird der Filter wiederhergestellt

### 3. Zurück-Buttons (product_detail.html, product_group.html)
- `document.referrer`-Check ersetzt durch `history.length > 1`
- Zurück-Button navigiert jetzt zuverlässig zur vorherigen Seite (Dashboard, Explorer, etc.)
- Fallback auf Explorer-Seite nur wenn kein Browser-History vorhanden

## Dateien
- `marketradar/app/views/api.py`
- `marketradar/app/templates/app/product_explorer.html`
- `marketradar/app/templates/app/product_detail.html`
- `marketradar/app/templates/app/product_group.html`
