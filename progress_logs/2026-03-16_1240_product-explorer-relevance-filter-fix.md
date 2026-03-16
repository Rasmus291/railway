# Progress Log – 2026-03-16_1240 – Product Explorer Relevance Filter Fix

## Goal
- „Locker/Streng“-Filter im Product Explorer funktionsfähig machen.

## Root Cause
- Frontend sendete den Query-Parameter `min_relevance`.
- Backend erwartet in `ProductViewSet.get_queryset()` den Parameter `relevance_min`.

## File Touched
- `marketradar/app/templates/app/product_explorer.html`

## Change
- In `loadProducts()` den Parameter von
  - `params.set('min_relevance', $relevance.value)`
  auf
  - `params.set('relevance_min', $relevance.value)`
  geändert.

## Verification
- Template-Datei auf Fehler geprüft: keine Editor/Pylance-Fehler.
- Parametername ist nun konsistent mit Backend-Filterlogik.

## Status
- DONE
