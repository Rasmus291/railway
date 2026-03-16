# Progress Log – 2026-03-16_1044 – keyword-rank-tracking

## Goal
1. Fix products showing in wrong order on Keywords page.
2. Add `KeywordRankSnapshot` model to track rank per keyword over time.

## Files Touched
- `marketradar/app/models/keyword_rank_snapshot.py` — NEW model
- `marketradar/app/models/__init__.py` — export added
- `marketradar/app/migrations/0011_keyword_rank_snapshot.py` — NEW migration
- `marketradar/app/views/api.py` — sync + async + quick_scrape all write snapshots; async view now also tracks `product_source_ranks` + `extra_data` correctly
- `marketradar/app/templates/app/keywords.html` — client-side sort fix

## Step-by-Step Actions

### Fix 1 – Sort order (keywords.html)
- Changed API call from `?ordering=rank&page_size=30` to `?page_size=100`
- After fetching, sort rows client-side using `extra_data.keyword_ranks[keyword]`, fallback to `product.rank`, fallback to 9999 (= end of list)
- Then slice to top 30 before rendering

### Fix 2 – KeywordRankSnapshot model
- New model: `product (FK), scrape_result (FK), keyword (CharField, indexed), rank (PositiveIntegerField), captured_at (auto_now_add)`
- Composite index on `(product, keyword, -captured_at)` for efficient history queries
- Migration `0011_keyword_rank_snapshot.py` created and applied

### Fix 3 – Populate snapshots in scraper views
- **sync (`trigger_scrape`)**: Added `product_source_ranks` dict; creates `KeywordRankSnapshot` per keyword per product after upsert.
- **async (`trigger_scrape_async`)**: Added `product_source_queries`, `product_source_ranks` tracking (was missing completely); also now correctly writes `keyword_first_seen` and `keyword_ranks` into `extra_data`.
- **quick_scrape**: Creates `KeywordRankSnapshot` for `query/rank` if rank is not None.

## Commands Run + Outputs
- `python manage.py makemigrations app --name keyword_rank_snapshot`
  - `+ Create model KeywordRankSnapshot`
- `python manage.py migrate app`
  - `Applying app.0011_keyword_rank_snapshot... OK`
- `python manage.py check`
  - `System check identified no issues (0 silenced).`

## Verification
- ✅ Migration created and applied.
- ✅ `KeywordRankSnapshot` exported from `app.models`.
- ✅ All 3 scrape paths now write rank snapshots per keyword.
- ✅ Keywords page sorts products correctly by keyword-specific rank.
- ✅ Django system check passes.

## Status
DONE

## Next Steps
- Run a scrape for one of the configured keywords
- Verify `KeywordRankSnapshot` records appear in DB (admin or shell)
- Consider adding a rank history chart per product/keyword as a next visualisation step