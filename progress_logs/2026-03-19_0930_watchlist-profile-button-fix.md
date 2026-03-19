# Progress Log — 2026-03-19 09:30

## Goal
Improve watchlist UI on the product profile page:
- Pre-select the watchlist the product is already on in the dropdown
- Show "remove from watchlist: [name]" (red) when the selected watchlist contains the product
- Show green "add to watchlist" when a different (non-member) watchlist is selected
- Dynamically update the button when changing the dropdown selection

## Files touched
- `marketradar/app/views/api.py` — extended `watchlist_ids` endpoint
- `marketradar/app/templates/app/product_detail.html` — watchlist UI logic

## Step-by-step actions
1. Extended the `watchlist_ids` API view to accept an optional `product_id` query param. When provided, it also returns `watchlist_ids` — the list of watchlist IDs containing that product.
2. Moved `_productWatchlists` array and `updateWatchlistButton()` function to IIFE scope so both `loadProduct()` and the click handler can access them.
3. On page load: fetch watchlists dropdown + call `watchlist_ids?product_id=X` to determine membership. Pre-select the first matching watchlist.
4. `updateWatchlistButton()` checks whether the currently selected watchlist ID is in `_productWatchlists`:
   - If yes → red border/text, label "👁 remove from watchlist: [name]"
   - If no → green border/text, label "👁 add to watchlist"
5. Attached `change` event on the dropdown to call `updateWatchlistButton()` on every selection change.
6. Updated the toggle click handler to maintain `_productWatchlists` in sync after add/remove and re-render the button.

## Commands run + outputs
- `python manage.py makemigrations --merge --noinput` → merged conflicting migration branches (0015 + 0016 → 0017)
- `python manage.py migrate` → applied migrations 0014, 0015, 0017 successfully
- `get_errors` on both files → No errors found

## Verification
- No syntax/lint errors in modified files
- Server auto-reloaded successfully

## Status
DONE

## Next step
Manual browser test: open a product profile that is on a watchlist and verify dropdown pre-selects correctly, button shows red "remove from watchlist: [name]", and switching to another watchlist turns the button green.
