# Fix: Unsichtbare Kacheln im Product Explorer

## Problem

Im Product Explorer (Kachelmodus) wurden jede zweite Kachel unsichtbar
dargestellt. Die API lieferte korrekt 64 Produkte (3 Seiten), aber im
Browser erschienen viele Kacheln ohne sichtbaren Inhalt.

## Root Cause

**Verschachtelte `<a>` Tags in renderTile und renderCard.**

In letzter Session wurden canonical_id-Chips in Links umgewandelt. Dabei
entstand ein verschachteltes `<a>` innerhalb der äußeren
`<a class="product-tile">`:

```html
<a class="product-tile" href="/product/123/">   <!-- äußeres <a> -->
    ...
    <div class="tile-footer">
        <a href="/product/group/P000001/">...</a>  <!-- INVALID: verschachtelt! -->
    </div>
</a>
```

HTML erlaubt keine verschachtelten `<a>` Tags (spec-violation). Browser
(Chrome/Safari) lösen das auf, indem sie das äußere `<a>` frühzeitig
schließen. Der Kachel-Inhalt nach dem verschachtelten `<a>` landet
außerhalb der Tile-Box → Kachel erscheint unsichtbar/leer.

## Fix

Die inneren `<a>` Tags durch `<span onclick="...window.location=...">` 
ersetzt — gleiche Navigation, aber HTML-valide:

```js
// Tile-Footer (renderTile):
`<span onclick="event.preventDefault();event.stopPropagation();
        window.location='/product/group/${p.canonical_id}/';"
      style="cursor:pointer;..." title="Zum Gruppen-Profil">
    ${p.canonical_id}
</span>`

// Stats (renderCard):
`<span onclick="..." class="stat-mini" style="cursor:pointer;">
    ${p.canonical_id}
</span>`
```

**File:** `marketradar/app/templates/app/product_explorer.html`

## Result

Alle Kacheln werden korrekt dargestellt. Klick auf canonical_id navigiert
weiterhin zur Gruppenprofilseite. Der Relevanzfilter bleibt auf
"Keine Relevanzfilter" als Standard.
