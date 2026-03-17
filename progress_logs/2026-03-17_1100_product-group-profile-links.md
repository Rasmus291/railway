# 2026-03-17_1100 — Product Group Profile Links

## Goal
Improve the product-profile concept so that each product gets a **platform-independent group profile** (canonical_id-centric), where all size variants (e.g. Zirkulin 6×200ml, 3×200ml, 1×200ml) appear as different rows under one shared identity. The existing group-page infrastructure was already in place — the missing piece was navigation links to it.

## Current State (before this run)
- `product_group.html` — already existed with full UI (variants table, KPI tiles, platform tags)  
- `GET /api/product-group/?canonical_id=Pxxxxxx` — already implemented and returns full group data  
- `product_detail.html` — the canonical_id badge was a plain `<span>`, not clickable  
- `product_explorer.html` — the canonical_id mini-stat and tile footer were plain text  
- Result: users could not navigate to the group profile from anywhere in the UI  

## Files Touched
- `marketradar/app/templates/app/product_explorer.html` (2 small edits)
- `marketradar/app/templates/app/product_detail.html` (1 small edit)

## Changes Made

### product_explorer.html — list card
```
Before: <div class="stat-mini">${p.canonical_id || ''}</div>
After:  <a class="stat-mini" href="/product/group/${p.canonical_id}/" ... >${p.canonical_id}</a>
        (uses event.stopPropagation so card click still goes to the single listing)
```

### product_explorer.html — tile card footer
```
Before: <span>${p.canonical_id || ''}</span>
After:  <a href="/product/group/${p.canonical_id}/" ...>${p.canonical_id}</a>
```

### product_detail.html — header badge
```
Before: <span class="pbadge pbadge-canonical">${p.canonical_id}</span>
After:  <a class="pbadge pbadge-canonical" href="/product/group/${p.canonical_id}/" ...>${p.canonical_id} ↗</a>
```

## Commands Run + Outputs
```
python manage.py check  →  System check identified no issues (0 silenced).
resolve('/product/group/P000001/')  →  product_group {'canonical_id': 'P000001'}
```

## Verification
- Django system check: 0 issues
- URL resolution confirmed: `/product/group/<canonical_id>/` → `product_group` view → `product_group.html`
- The group template was already complete (variants table, KPI tiles, platform badges, API call to `/api/product-group/`)

## Status
DONE

## Next Steps
- Consider adding "Zum Gruppenprofi" button also on the product detail's cross-platform section header
- The `find_size_variant` logic searches **all platforms** already — if Zirkulin listings on Amazon are not grouping, check that the brand FK or seller_name is set correctly on those products
- To force re-grouping of existing products: run `assign_canonical_id` on all products via a management command
