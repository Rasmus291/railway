# Progress Log – 2026-03-17_0848 – Filter: Sport/Fitness nicht mehr hard-exclude

## Goal
- Sport-/Fitness-Produkte sollen nicht mehr aus dem Datensatz entfernt werden.
- Stattdessen sollen sie einfach keinen zusätzlichen Relevanz-Bonus erhalten.

## File Touched
- `marketradar/app/shared/lavita_filter.py`

## Change
- In `BLOCKLIST_KEYWORDS` alle Sport/Fitness-Begriffe entfernt (z. B. `Protein`, `Whey`, `BCAA`, `Creatine`, `Fitness`, `Bodylab`, ...).
- Kommentar ergänzt: Sport/Fitness bleibt im Dataset; Bewertung läuft über Scoring-Signale statt hartem Ausschluss.

## Verification
- Editor/Pylance: keine Fehler.
- `python manage.py check` → **System check identified no issues (0 silenced).**

## Status
- DONE
