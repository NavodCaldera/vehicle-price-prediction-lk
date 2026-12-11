# Vehicle Price Prediction System (Sri Lanka)

A price model for every vehicle type on riyasewana.com, retrained daily on fresh listings.

**Stage 1 (this stage): daily data collection.** Later stages will add cleaning, daily retraining and an app.

## How the daily scrape works

1. For each of the site's 8 categories (cars, SUVs, vans, motorcycles, three-wheelers, lorries, pickups,
   heavy-duties), it reads search pages newest-first and keeps listings not already in the database.
   A category stops at the first page with nothing new, or after `MAX_PAGES_PER_CATEGORY` (10) pages.
2. It fetches each new listing page and saves the vehicle facts to `data/listings.sqlite`.
3. It stops cleanly after `MAX_HOURS` (6). Whatever it saved is kept, and the next run carries on.
4. It deletes listings posted more than `RETENTION_DAYS` (90) ago, so the data follows the current market.
5. It records the run in the `runs` table and writes a log to `logs/scrape_YYYY-MM-DD.log`.

Polite scraping: one request at a time, at least 15 s apart, with an honest User-Agent. Paths that robots.txt
disallows are never fetched. Any block (an error status, a CAPTCHA, or 5 removed ads in a row) stops the run at once.
Ad descriptions, seller names, phone numbers, emails, links and number plates are never stored. The database is
public (it is committed to this repo), so it holds vehicle facts only.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

## Run

```powershell
.venv\Scripts\python -m src.scraper.run_daily                                    # full daily run
.venv\Scripts\python -m src.scraper.run_daily --categories cars --max-pages 1    # quick test
```

### Daily on GitHub Actions (main way)

[.github/workflows/daily_scrape.yml](.github/workflows/daily_scrape.yml) runs the scraper every day at 02:00 Sri
Lanka time (20:30 UTC). It then commits the updated `data/listings.sqlite` back to the repo, because GitHub's
machines start empty each run. The log is kept as a run artifact for 14 days. To start a run by hand, open the
repo's **Actions** tab, choose **Daily scrape**, then **Run workflow**.

### Daily on this PC (alternative)

Windows Task Scheduler, 02:00 by default; if the PC is off then, it runs once it is back on:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1 -At 02:00
```

## Data: `listings` table

| column | meaning |
|---|---|
| listing_id | site's listing number |
| category | site category (cars, motorcycles, ...) |
| make, model, yom, mileage_km, engine_cc, fuel_type, transmission, condition, town | vehicle facts |
| price_lkr, is_negotiable | asking price; empty when the ad shows no price |
| posted_at, scraped_at | ad date, and the date we fetched it |
| options | option tags listed on the ad |
| extra | JSON of fields specific to a category (e.g. Start Type for motorcycles) |
