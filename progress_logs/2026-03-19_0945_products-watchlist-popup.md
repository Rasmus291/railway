# Progress Log — 2026-03-19 09:45

## Goal
Add a watchlist popup to the Produkte (products) page table so users can select which watchlist
to add/remove a product from via a popup that appears over the button, rather than relying
on the top filter dropdown.

## Files touched
- `marketradar/app/templates/app/products.html` — added popup CSS, HTML, and JS

## Step-by-step actions
1. Added watchlist popup CSS styles (`.wl-popup`, `.wl-popup-header`, etc.) matching the
   existing product_explorer popup design.
2. Added popup HTML element (`<div class="wl-popup" id="wlPopup">`) with dropdown, create
   button, and add/remove toggle button.
3. Replaced the direct `toggleWatchlist()` function with full popup logic:
   - `openWlPopup(productId, anchorEl)` — positions popup near the clicked button, queries
     `/api/watchlist/ids/?product_id=X` to auto-select the watchlist the product is on,
     then calls `checkPopupState()`.
   - `checkPopupState()` — checks if selected watchlist contains the product and updates
     the toggle button (red "remove from watchlist: [name]" or green "add to watchlist").
   - Toggle button click → calls `/api/watchlist/toggle/` and updates both the popup button
     and the table row button.
   - Create button → creates a new watchlist, selects it, and refreshes both the popup
     and the filter dropdown.
   - Close via × button, Escape key, or clicking outside.
4. Changed the table row button click handler from direct toggle to opening the popup.
5. Pre-loads all watchlists on page init with `loadAllWatchlists()`.

## Commands run + outputs
- `get_errors` for `products.html` → No errors found
- Server auto-reloaded, browser opened at http://localhost:8000/products/

## Verification
- No syntax/lint errors
- Server running and reloaded

## Status
DONE

## Next step
Manual browser test: click the 👁 button on a product in the table, verify the popup appears
positioned correctly, auto-selects the right watchlist, and shows the correct add/remove state.
