"""SQLite store for listings and a log of daily runs."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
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


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def known_ids(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute("SELECT listing_id FROM listings")}


def save_listing(conn: sqlite3.Connection, row: dict, scraped_at: str) -> None:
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
