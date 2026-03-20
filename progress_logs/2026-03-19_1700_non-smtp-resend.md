# Run Log — 2026-03-19 17:00

## Goal
Einen alternativen E-Mail-Versandweg ohne SMTP einbauen und testen.

## Files touched
- `.env`
- `marketradar/settings.py`
- `marketradar/app/management/commands/send_weekly_dashboard_email.py`
- `progress_logs/2026-03-19_1700_non-smtp-resend.md`

## Step-by-step actions
1. Weekly-Mail-Command erweitert um Delivery-Modus (`smtp` oder `resend`).
2. Resend-HTTP-API Versandfunktion implementiert (ohne neue Abhängigkeit, via `urllib`).
3. Settings um `EMAIL_DELIVERY_MODE`, `RESEND_API_KEY`, `RESEND_API_URL` ergänzt.
4. `.env` um neue Felder ergänzt.
5. Dry-Run mit `--delivery resend` erfolgreich ausgeführt.
6. Lauf ohne `--dry-run` verifiziert, dass bei fehlendem Key ein klarer Fehler kommt.

## Commands run + outputs
1. `python manage.py send_weekly_dashboard_email --delivery resend --dry-run --days 7 --limit 3 --relevance-min 1`
   - Output: `Dry run successful. No email sent.`
   - Output: `Delivery mode: resend`

2. `python manage.py send_weekly_dashboard_email --delivery resend --days 7 --limit 1 --relevance-min 1`
   - Output: `CommandError: RESEND_API_KEY is missing. Set it in environment to use --delivery resend.`

## Verification
- Non-SMTP Versandpfad ist im Command aktivierbar und funktioniert im Dry-Run.
- Fehlender API-Key wird sauber und eindeutig gemeldet.

## Status
DONE

## Next step
- `RESEND_API_KEY` in `.env` setzen und erneut senden mit `--delivery resend`.
