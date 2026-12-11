"""SQLite store for listings and a log of daily runs."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    listing_id    TEXT PRIMARY KEY,
    category      TEXT NOT NULL,
    make          TEXT, model TEXT, yom INTEGER, mileage_km INTEGER, engine_cc INTEGER,
    fuel_type     TEXT, transmission TEXT, condition TEXT, town TEXT,
    price_lkr     INTEGER, is_negotiable INTEGER,
    posted_at     TEXT,          -- date on the ad (YYYY-MM-DD)
    scraped_at    TEXT NOT NULL, -- date we fetched it
    options       TEXT,
    extra         TEXT           -- JSON: category-specific fields (e.g. Start Type for motorcycles)
);
CREATE INDEX IF NOT EXISTS idx_listings_posted ON listings(posted_at);
CREATE TABLE IF NOT EXISTS backfill (
    category  TEXT PRIMARY KEY,
    next_page INTEGER NOT NULL,  -- next search page to read
    done      INTEGER NOT NULL   -- 1 once the category's last page was reached
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT, finished_at TEXT, status TEXT,
    new_listings INTEGER, pruned INTEGER, requests INTEGER, note TEXT
);
"""

COLUMNS = [
    "listing_id", "category", "make", "model", "yom", "mileage_km", "engine_cc", "fuel_type", "transmission",
    "condition", "town", "price_lkr", "is_negotiable", "posted_at", "scraped_at", "options", "extra",
]


TEXT_SCHEMA = """
CREATE TABLE IF NOT EXISTS descriptions (
    listing_id  TEXT PRIMARY KEY,
    scraped_at  TEXT NOT NULL,
    description TEXT
);
"""


def connect_text(path: Path) -> sqlite3.Connection:
    """Local-only store of scrubbed descriptions (never published)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(TEXT_SCHEMA)
    return conn


def save_description(conn: sqlite3.Connection, listing_id: str, description: str, scraped_at: str) -> None:
    conn.execute("INSERT OR REPLACE INTO descriptions VALUES (?, ?, ?)", (listing_id, scraped_at, description))
    conn.commit()


def prune_descriptions(text_conn: sqlite3.Connection, listings_db: Path) -> int:
    """Delete descriptions whose listing is no longer in the main database (same 90-day window)."""
    text_conn.execute("ATTACH DATABASE ? AS main_db", (str(listings_db),))
    cur = text_conn.execute(
        "DELETE FROM descriptions WHERE listing_id NOT IN (SELECT listing_id FROM main_db.listings)")
    text_conn.commit()
    text_conn.execute("DETACH DATABASE main_db")
    return cur.rowcount


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def known_ids(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT listing_id FROM listings")}


def save_listing(conn: sqlite3.Connection, row: dict, scraped_at: str) -> None:
    # COLUMNS has no description: it never enters the public database.
    values = {**row, "scraped_at": scraped_at, "extra": json.dumps(row.get("extra") or {}, ensure_ascii=False)}
    placeholders = ", ".join("?" for _ in COLUMNS)
    conn.execute(
        f"INSERT OR REPLACE INTO listings ({', '.join(COLUMNS)}) VALUES ({placeholders})",
        [values.get(c) for c in COLUMNS],
    )
    conn.commit()


def prune(conn: sqlite3.Connection, retention_days: int, today: date) -> int:
    """Delete listings older than the retention window (by ad date, or scrape date when the ad has none)."""
    cutoff = (today - timedelta(days=retention_days)).isoformat()
    cur = conn.execute("DELETE FROM listings WHERE COALESCE(posted_at, scraped_at) < ?", (cutoff,))
    conn.commit()
    return cur.rowcount


def log_run(conn: sqlite3.Connection, **fields) -> None:
    keys = list(fields)
    conn.execute(f"INSERT INTO runs ({', '.join(keys)}) VALUES ({', '.join('?' for _ in keys)})", list(fields.values()))
    conn.commit()


def backfill_state(conn: sqlite3.Connection, categories: list[str]) -> dict[str, dict]:
    """Per category: the next search page to read and whether the backfill is done (new categories start at 1)."""
    rows = {c: {"next_page": p, "done": bool(d)} for c, p, d in conn.execute("SELECT * FROM backfill")}
    return {c: rows.get(c, {"next_page": 1, "done": False}) for c in categories}


def save_backfill(conn: sqlite3.Connection, category: str, next_page: int, done: bool) -> None:
    conn.execute("INSERT OR REPLACE INTO backfill VALUES (?, ?, ?)", (category, next_page, int(done)))
    conn.commit()


def last_finished(conn: sqlite3.Connection) -> datetime | None:
    row = conn.execute("SELECT MAX(finished_at) FROM runs").fetchone()
    if not row or not row[0]:
        return None
    ts = datetime.fromisoformat(row[0])
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)
