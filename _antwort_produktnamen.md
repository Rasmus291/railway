# Woher kommen die Produktnamen?

Der Produktname ist GENAU der Titel, wie er auf der jeweiligen Verkaufsplattform angezeigt wird.
Es findet KEINE Umbenennung oder Normalisierung des Namens statt.

## Quellen pro Plattform

| Plattform                         | Scraper-Datei                                      | Quellfeld              |
|-----------------------------------|-----------------------------------------------------|------------------------|
| Amazon                            | marketradar/app/scrapers/amazon.py, Zeile 28        | item.get("title", "")  |
| eBay                              | marketradar/app/scrapers/ebay.py, Zeile 24          | item.get("title", "")  |
| Etsy                              | marketradar/app/scrapers/etsy.py, Zeile 80          | item.get("title", "")  |
| Firecrawl (DocMorris, DM etc.)    | marketradar/app/scrapers/firecrawl_base.py, Zeile 146 | item.get("name", "")   |
| Firecrawl Search                  | marketradar/app/scrapers/firecrawl_search.py, Zeile 628 | item.get("name", "") |
| Otto                              | marketradar/app/scrapers/otto.py, Zeile 170         | item.get("name", "")   |

## Ablauf

1. Scraper holt Daten von der Plattform-API (z.B. Amazon Product API gibt "title" zurueck)
2. Der Titel wird als "name" in das ScrapedProduct-Dataclass geschrieben
   (Datei: marketradar/app/scrapers/dataclasses.py, Zeile 11)
3. Das ScrapedProduct wird dann als Product in die DB gespeichert - der Name bleibt 1:1

Kurz: Der Name auf der Plattform = der Name in MarketRadar. Kein Unterschied.
