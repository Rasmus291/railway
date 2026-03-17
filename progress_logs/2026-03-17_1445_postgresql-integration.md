# 2026-03-17_1445 — PostgreSQL Integration

## Goal
Migrate the project from SQLite to PostgreSQL. Keep reversibility: SQLite remains as fallback if DB_ENGINE is not set in .env.

## Files Touched
- `.env` — added DB_* variables for PostgreSQL connection
- `marketradar/settings.py` — DATABASES block now reads from .env with SQLite fallback
- `requirements.txt` — added psycopg2-binary~=2.9

## Step-by-Step Actions

### 1. Install psycopg2-binary
```
pip install psycopg2-binary
→ Successfully installed psycopg2-binary-2.9.11
```

### 2. Add DB variables to .env
```dotenv
DB_ENGINE=django.db.backends.postgresql
DB_HOST=localhost
DB_PORT=5432
DB_NAME=Produktradar
DB_USER=postgres
DB_PASSWORD=postgres
```

### 3. Update settings.py DATABASES block
New logic: if DB_ENGINE is set → use PostgreSQL config; else → fall back to SQLite.
```python
_DB_ENGINE = os.getenv('DB_ENGINE', '')
if _DB_ENGINE:
    DATABASES = {'default': {'ENGINE': _DB_ENGINE, 'NAME': ..., ...}}
else:
    DATABASES = {'default': {'ENGINE': 'sqlite3', 'NAME': BASE_DIR/'db.sqlite3'}}
```

### 4. Run migrations
```
python manage.py migrate
→ All 22 migrations applied OK on PostgreSQL
```

### 5. Verify connection
```
python -c "from marketradar.app.models import Platform; print(Platform.objects.count())"
→ DB-Verbindung OK, Plattformen: 0
```

## Status: DONE

## Important Note
The existing SQLite data (scraped products, platforms, KPI snapshots) is NOT automatically transferred to PostgreSQL. The new PostgreSQL database is empty.

## Next Steps (if you want to keep existing data)
Option A — Re-scrape: run scraping jobs again to populate PostgreSQL fresh.
Option B — Data migration: 
  1. Dump from SQLite: `python manage.py dumpdata > backup.json`
  2. Switch to PostgreSQL and apply migrations
  3. Load data: `python manage.py loaddata backup.json`

To switch back to SQLite, just comment out the DB_ENGINE line in .env.
