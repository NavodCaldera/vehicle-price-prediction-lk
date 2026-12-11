"""Settings shared by the daily scraper."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "listings.sqlite"
# Scrubbed ad descriptions for the text-feature experiment. Kept on this laptop only: gitignored, never pushed.
TEXT_DB_PATH = DATA_DIR / "local" / "descriptions.sqlite"
LOG_DIR = PROJECT_ROOT / "logs"

BASE_URL = "https://riyasewana.com"
USER_AGENT = "vehicle-price-study/0.1 (university coursework; daily, one request at a time)"
DELAY_S = 15.0  # minimum pause between two requests (set by the user, 11 Dec 2026)
TIMEOUT_S = 30

# Every vehicle category on the site (checked 11 Dec 2026).
CATEGORIES = ["cars", "suvs", "vans", "motorcycles", "three-wheels", "lorries", "pickups", "heavy-duties"]

# Fresh part of a run: a category stops at the first search page with no unseen listings, or after this many pages.
# Older listings are collected by the backfill (see run_daily.py), so this is only a safety cap.
MAX_FRESH_PAGES = 50

# Listings posted more than this many days ago are deleted, so the model trains on the current market.
RETENTION_DAYS = 90

# A run stops cleanly after this long and keeps what it saved; the next run continues (15 s x 1,400 requests ~ 6 h).
MAX_HOURS = 6.0

# Commit and push the database to GitHub after every this many new listings (user's choice, 12 Dec 2026).
PUSH_EVERY = 10

# Once the backfill is complete, a run is skipped if the last one finished less than this long ago.
COOLDOWN_HOURS = 3.0

# Paths disallowed by https://riyasewana.com/robots.txt (checked 11 Dec 2026).
DISALLOWED_PATHS = (
    "/vehicle_more.php",
    "/login.php",
    "/add-favorite.php",
    "/get-phone.php",
    "/get-price-range.php",
    "/sug.php",
)
