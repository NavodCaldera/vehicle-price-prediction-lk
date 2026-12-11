# Vehicle Price Prediction System (Sri Lanka)

A price model for every vehicle type on riyasewana.com, retrained daily on fresh listings.

**Stage 1 (this stage): daily data collection.** Later stages will add cleaning, daily retraining and an app.

## How the scrape works

Each run has two parts, across the site's 8 categories (cars, SUVs, vans, motorcycles, three-wheelers, lorries,
pickups, heavy-duties):

1. **Fresh:** for each category, it reads the newest search pages and fetches listings not yet in the database,
   stopping at the first page with nothing new.
2. **Backfill:** it walks deeper into the results to collect the older listings still on the site (nearly all are
   under 90 days old). Each category remembers its next page in the `backfill` table, so every run carries on where
   the last one stopped. Categories take turns one page at a time; a category is done at its last page.

Then it deletes listings posted more than `RETENTION_DAYS` (90) ago, records the run in the `runs` table and writes a
log to `logs/scrape_YYYY-MM-DD.log`. A run stops cleanly after `MAX_HOURS` (6) and keeps what it saved. Every `PUSH_EVERY` (10) new
listings it commits and pushes the database to GitHub, so a closed or crashed run loses at most 9 listings there.

At one request every 15 s, the full backfill (~86,000 listings, Dec 2026) needs about 360 hours of scraping, so it
spreads over many days of laptop use. After that, runs only collect new listings.

Polite scraping: one request at a time, at least 15 s apart, with an honest User-Agent. Paths that robots.txt
disallows are never fetched. Any block (an error status, a CAPTCHA, or 5 removed ads in a row) stops the run at once.
The public database (committed to this repo) holds vehicle facts only. Ad descriptions, with phone numbers, emails,
links and number plates removed, are kept in `data/local/descriptions.sqlite` on the laptop only (gitignored) for the
text-feature experiment, and pruned with the same 90-day window. Seller names and photos are never stored.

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

### Automatic runs on the laptop

The site blocks GitHub's servers (HTTP 403, 11 Dec 2026), so scraping runs on the laptop. The GitHub workflow is
kept but disabled. A Windows scheduled task runs `scripts\run_daily.ps1`:

- when you log on, whenever a network (Wi-Fi) connects, and every hour; only with a network, one copy at a time,
  so during the backfill runs follow each other back to back;
- once the backfill is complete, a run is skipped if the last one finished less than 3 hours ago;
- after scraping, it commits `data/listings.sqlite` and pushes it to GitHub (`logs\git_<date>.log`).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1     # set up (or update)
Start-ScheduledTask VehiclePriceDailyScrape                            # run now
Unregister-ScheduledTask VehiclePriceDailyScrape                       # remove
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
