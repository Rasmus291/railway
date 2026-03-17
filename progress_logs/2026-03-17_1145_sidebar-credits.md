# SerpApi Credits in Sidebar

**Datum:** 2026-03-17 11:45  
**Status:** DONE

## Goal
Show SerpApi credit usage in the sidebar navigation, visible on every page.

## Files Touched
- `marketradar/app/templates/app/base.html` — added credits widget at bottom of sidebar + JS to load from API
- `marketradar/app/static/css/styles.css` — added `display:flex; flex-direction:column;` to `.sidebar` so credits stick to bottom

## How It Works
- On every page load, a small JS snippet fetches `/api/serpapi-account/`
- Sidebar shows: "🔑 SerpApi" label, "X / Y übrig" text, and a thin progress bar
- Bar color: green (<50%), yellow (50-80%), red (>80%)
- Fails silently if the API is unreachable

## Verification
```
GET / → sidebar-credits, sidebar-credits-bar, serpapi-account all FOUND
```

## Next Steps
- Visual check in browser
