# Feature: Product Explorer zeigt Produktgruppen

## Änderung

Der Product Explorer (🔎 Product Profiles) zeigt jetzt **Produktgruppen**
statt einzelner Produkte. Jede `canonical_id` bekommt genau eine Kachel,
die alle Varianten und Plattformen zusammenfasst.

## Neuer API-Endpunkt

`GET /api/product-groups/` — Liste aller canonical_id-Gruppen

Query-Parameter:
- `search` — Produktname enthält Suchbegriff  
- `platform` — Filter nach Plattform-ID
- `ordering` — Sortierung (`-last_seen_at`, `base_name`, `price_min`, usw.)
- `page`, `page_size` — Paginierung

Response pro Gruppe:
```json
{
  "canonical_id": "P000002",
  "base_name": "Zirkulin Vital Mikronährstoffkonzentrat",
  "thumbnail": "https://...",
  "variant_count": 3,
  "platform_count": 1,
  "platforms": ["docmorris"],
  "price_min": 14.99,
  "price_max": 79.99,
  "avg_rating": 4.5,
  "total_reviews": 312,
  "last_seen_at": "2026-03-17T..."
}
```

## Frontend-Änderungen

`product_explorer.html`:
- `API_BASE` geändert: `/api/products/` → `/api/product-groups/`
- `renderTile()` neu: zeigt Gruppenname, Thumbnail, Plattform-Badges,
  Preisbereich, Rating — klick führt direkt zu `/product/group/<cid>/`
- `renderCard()` neu: Listenansicht für Gruppen
- Filter-Chips: Marken, Kategorien, Relevanz entfernt (nicht für Gruppen relevant)  
  Neue Sortieroptions: `base_name`, `price_min`, `variant_count`
- Stats-Bar: "Produktgruppen" statt "Produkte"

## Ergebnis

- 64 Einzelprodukte → 57 Produktgruppen im Explorer
- Zirkulin (alle 3 Größen) → 1 Kachel → klick auf P000002-Profil
- Kein redundantes Anzeigen von Size-Varianten mehr
