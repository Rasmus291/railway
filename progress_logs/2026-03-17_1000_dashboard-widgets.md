# Dashboard Widgets: Neue Konkurrenten, Rank-Bewegungen, Preis-Änderungen

**Date:** 2026-03-17  
**Branch:** main (HEAD: abcaf2d)

---

## Ziel

Dashboard mit 3 Live-Widgets ausstatten:
1. 🆕 Neue Konkurrenten (letzte N Tage)
2. 📈 Rank-Bewegungen (Aufsteiger & Absteiger)
3. 💰 Preis-Änderungen (Erhöhungen & Senkungen)

Jedes Widget zeigt Produkt-Bild, Name (als Link), Platform-Badge und relevante KPIs.

---

## Implementierte Änderungen

### 1. Neue API-Endpoints — `marketradar/app/views/api.py`

#### `dashboard_new_competitors`
- Route: `GET /api/dashboard/new-competitors/?days=7&limit=10&relevance_min=1`
- Gibt Produkte zurück, die in den letzten N Tagen erstmals gesehen wurden und über dem Relevanz-Schwellwert liegen
- Response: `{count, days, results: [{id, name, url, platform, price, rating, thumbnail, relevance_score, first_seen_at}]}`

#### `dashboard_rank_movers`
- Route: `GET /api/dashboard/rank-movers/?days=7&limit=5&relevance_min=1`
- Vergleicht aktuellen Rank mit dem ältesten Rank-Snapshot in den letzten N Tagen
- Response: `{climbers: [...], fallers: [...], days}`
- Jedes Item: `{id, name, url, platform, rank, rank_previous, rank_delta, thumbnail, relevance_score}`

#### `dashboard_price_movers`
- Route: `GET /api/dashboard/price-movers/?days=7&limit=5&relevance_min=1`
- Vergleicht aktuellen Preis mit dem ältesten Preis-Snapshot in den letzten N Tagen
- Response: `{increases: [...], decreases: [...], days}`
- Jedes Item: `{id, name, url, platform, price, price_previous, price_delta, price_delta_pct, thumbnail, relevance_score}`

### 2. URL-Registrierung — `marketradar/app/urls.py`

Neue Routen hinzugefügt:
```python
path("dashboard/new-competitors/", dashboard_new_competitors, name="dashboard-new-competitors"),
path("dashboard/rank-movers/", dashboard_rank_movers, name="dashboard-rank-movers"),
path("dashboard/price-movers/", dashboard_price_movers, name="dashboard-price-movers"),
```

### 3. Views-Exports — `marketradar/app/views/__init__.py`

`dashboard_new_competitors`, `dashboard_rank_movers`, `dashboard_price_movers` exportiert.

### 4. Dashboard HTML + JS — `marketradar/app/templates/app/dashboard.html`

Drei Widget-Karten unter der Plattform-Vergleichstabelle:

```html
<section id="dashboard-live-widgets" style="display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:1.5rem; margin-top:2rem;">
  <div id="widget-new" class="kpi-card">  <!-- blauer Header -->
  <div id="widget-rank" class="kpi-card"> <!-- dunkelblauer Header -->
  <div id="widget-price" class="kpi-card"> <!-- amber Header -->
</section>
```

JS-Hilfsfunktionen:
- `platBadge(name)` — farbiger Platform-Badge (Amazon=orange, eBay=rot, Otto=lila, Google=blau)
- `productRow(p, extraHtml)` — rendert eine Produktzeile mit 44×44 Thumbnail, Name als Link, Badge + Extra-Info

Fetch-Calls beim Page-Load für alle 3 Widgets; Rank/Preis-Widgets zeigen jeweils
▲ Aufsteiger- und ▼ Absteiger-Sektionen.

---

## Getestete Ergebnisse

| Endpoint | Resultat |
|---|---|
| `/api/dashboard/new-competitors/?days=7&limit=3&relevance_min=1` | `count=3, first="Curcumin Extrakt 45"` ✅ |
| `/api/dashboard/rank-movers/?days=7&limit=3&relevance_min=1` | `climbers=3, fallers=3` ✅ |
| `/api/dashboard/price-movers/?days=7&limit=3&relevance_min=1` | `increases=3, decreases=3` ✅ |

---

## Weitere Änderungen dieser Session

### Relevanz-Filter im Product Explorer wiederhergestellt
Nach Merge-Konflikt war der Filter-Chip verschwunden. Wiederhergestellt an 4 Stellen:
1. HTML-Chip (`#chip-relevance`) mit Optionen: Sehr locker / Locker / Normal (default) / Streng / Sehr streng
2. JS DOM-Ref: `const $relevance = document.getElementById('filterRelevance');`
3. API-Param: `params.set('relevance_min', $relevance.value)`
4. Event-Listener-Array: `[$platform, $sort, $relevance].forEach(...)`

`relevance_min`-Unterstützung auch zu `product_groups_list` API hinzugefügt.

### Merge-Konflikte behoben (Commit abcaf2d)
- `firecrawl_search.py`, `urls.py`, `views/__init__.py`, `views/api.py`
- Fehlende `})` in `api.py` nach `enrich_amazon_descriptions` behoben

### Migration 0013 angewendet
- `0013_platform_needs_js_render` — fügt `needs_js_render` BooleanField zu Platform hinzu
- `python manage.py migrate` ausgeführt

---

## Kein Breaking Change

Alle bestehenden Endpoints unverändert. Neue Endpoints sind additiv.
