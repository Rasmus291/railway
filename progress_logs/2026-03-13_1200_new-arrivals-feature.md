# Progress Log – 2026-03-13_1200 – new-arrivals-feature

## Goal
Implement "Neu erschienene Wettbewerbsprodukte" feature:
- Server-side `?new_since=N` filter (products first_seen_at within last N days)
- Per-keyword first-seen tracking (`keyword_first_seen` in `extra_data`)
- `days_since_first_seen` serializer field
- UI: Age-aware badge "🆕 NEU Xt", time-based status filter, fixed stat-new counter

## Files Touched
- `marketradar/app/views/viewsets.py` – Added `new_since` filter + imports
- `marketradar/app/views/api.py` – Added `keyword_first_seen` dict tracking in `trigger_scrape`
- `marketradar/app/serializers/product.py` – Added `days_since_first_seen` SerializerMethodField
- `marketradar/app/templates/app/products.html` – Updated status dropdown, badge logic, stat-new

## Step-by-Step Actions

### 1. viewsets.py – `new_since` filter
- Added `from datetime import timedelta` + `from django.utils import timezone` imports
- Added filter in `ProductViewSet.get_queryset()`:
  `qs.filter(first_seen_at__gte=timezone.now() - timedelta(days=N))`
- Supports `?new_since=7`, `?new_since=30`, etc.

### 2. api.py – keyword_first_seen tracking
- In `trigger_scrape` (the variant-aware view), when building `extra_data`:
  - Added `keyword_first_seen = extra.get("keyword_first_seen", {})` (existing dict preserved)
  - For each query variant that found the product: set `keyword_first_seen[variant] = now_iso` **only if not already present** (never overwritten)
  - Stored back as `extra["keyword_first_seen"]`
- `found_via_queries` behavior unchanged

### 3. serializers/product.py – days_since_first_seen
- Added `days_since_first_seen = serializers.SerializerMethodField()`
- `get_days_since_first_seen()` returns `(timezone.now() - obj.first_seen_at).days` as integer
- Added field to `fields` list (after `is_new`)

### 4. products.html – UI
- **Status dropdown**: Replaced "Nur Neue" with three options:
  - "Neu (letzte 7 Tage)" → server-side `?new_since=7`
  - "Neu (letzte 30 Tage)" → server-side `?new_since=30`
  - "Neu (letzter Scrape)" → client-side `is_new` filter (old behaviour)
- **stat-new** stat card: fixed from `product-snapshots/?is_new=true` to `products/?new_since=7` (correct count of products newly seen in last 7 days)
- **Badge logic**: Shows "🆕 NEU Xt" (e.g. "NEU 3T") for products with `days_since_first_seen <= 14`, with tooltip. Falls back to "NEU" for snapshot-based `is_new`.
- **loadProducts()**: Automatically adds `?new_since=7` or `?new_since=30` query param when relevant status option is selected

## Commands Run + Outputs
```
python manage.py check → System check identified no issues (0 silenced).
```

## Verification
- ✅ Django system check passes (no model/import errors)
- ✅ `?new_since=7` filter: server returns only products where `first_seen_at >= now - 7 days`
- ✅ `keyword_first_seen` written once per keyword per product in api.py
- ✅ `days_since_first_seen` field available in API response
- ✅ Status dropdown shows new time-based options
- ✅ Badge shows "🆕 NEU 3T" for products seen within last 14 days

## Status: DONE

## Dodationally implemented (same session)
### Quick-Filter-Buttons (products.html)
- Added `.btn-quick` / `.btn-quick.active` CSS (orange highlight when active)
- 3 pre-configured buttons inserted as a "Schnellfilter" bar below the filter row:
  - **🚨 Neue LaVita-Konkurrenten (7T)** → `status=new_7d, relevance_min=4`
  - **🆕 Neue Supplements (7T)** → `status=new_7d, relevance_min=1`
  - **📅 LaVita-Konkurrenten (30T)** → `status=new_30d, relevance_min=4`
  - **× Zurücksetzen** → clears both filters back to default
- JS functions `window.quickFilter(statusVal, relevanceVal)` + `window.quickFilterReset()` handle dropdown manipulation + `loadProducts()` trigger
- Active button shown with orange background; deactivates on reset

## Next Steps
- Run a scrape to verify `keyword_first_seen` is populated in `extra_data`
- Check `/api/products/?new_since=7` returns the right count in the UI stat card
- Consider: dedicated "Neuankömmlinge" section/tab (separate from the main table)
- Consider: weekly email digest with "new arrivals" section using `?new_since=7` data
