"""Scrape riyasewana.com: new listings in every vehicle category, plus a backfill of older ones, then prune.

Each run has two parts:
  1. Fresh: for each category, read search pages 1, 2, ... and fetch listings not yet in the database, until a page
     (after page 1, which may hold only promoted ads) has nothing new.
  2. Backfill: walk deeper into the results to collect the older listings still on the site. Each category remembers
     the next page to read (table `backfill`), so later runs carry on where this one stopped. Categories take turns
     one page at a time, so a big category (cars) does not starve the others. A category is done at its last page.
Every config.PUSH_EVERY new listings the database is committed and pushed to GitHub. Finally listings older than
--retention-days are deleted.

The run stops cleanly at --max-hours and keeps what it saved. A block (non-200, CAPTCHA, many removed ads in a row)
stops it at once. Once every category's backfill is done, a run is skipped if the last one finished less than
--cooldown-hours ago (the task scheduler starts it hourly and at log-on / network connect).

Run from the project folder:
    python -m src.scraper.run_daily
    python -m src.scraper.run_daily --categories heavy-duties --max-hours 0.2      # quick test
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta

from src.scraper import config
from src.scraper.checkpoint import push_database
from src.scraper.fetch import ListingGone, PoliteFetcher, ScrapeBlocked
from src.scraper.parse import listing_number, parse_listing_page, parse_search_page
from src.scraper.store import (
    backfill_state, connect, connect_text, known_ids, last_finished, log_run, prune, prune_descriptions,
    save_backfill, save_description, save_listing,
)

log = logging.getLogger("scraper")


class TimeUp(Exception):
    """The run reached its time limit."""


def search_url(category: str, page: int) -> str:
    url = f"{config.BASE_URL}/search/{category}"
    return url if page == 1 else f"{url}?page={page}"


class Run:
    def __init__(self, conn: sqlite3.Connection, text_conn: sqlite3.Connection, fetcher: PoliteFetcher,
                 deadline: float, push_every: int = 0, push=push_database):
        self.conn, self.text_conn, self.fetcher, self.deadline = conn, text_conn, fetcher, deadline
        self.seen = known_ids(conn)
        self.today = date.today().isoformat()
        self.saved = 0
        self.push_every, self.push = push_every, push

    def _check_time(self) -> None:
        if time.monotonic() > self.deadline:
            raise TimeUp

    def page(self, category: str, page: int) -> tuple[int, int]:
        """Read one search page and fetch its unseen listings. Returns (listings on page, new ones)."""
        self._check_time()
        urls = parse_search_page(self.fetcher.get(search_url(category, page)))
        new = [u for u in urls if listing_number(u) not in self.seen]
        for url in new:
            self._check_time()
            self.seen.add(listing_number(url))
            try:
                row = parse_listing_page(self.fetcher.get(url), url, category)
            except ListingGone:
                continue
            if row:
                save_listing(self.conn, row, self.today)
                save_description(self.text_conn, row["listing_id"], row["description"], self.today)
                self.saved += 1
                if self.push_every and self.saved % self.push_every == 0:
                    self.push(f"data: scrape checkpoint ({self.saved} new this run)")
        return len(urls), len(new)

    def fresh(self, category: str, max_pages: int) -> None:
        total = 0
        for page in range(1, max_pages + 1):
            n_urls, n_new = self.page(category, page)
            total += n_new
            if n_urls == 0 or (n_new == 0 and page > 1):
                break
        log.info("fresh %s: %d new listings", category, total)

    def backfill(self, categories: list[str]) -> None:
        state = backfill_state(self.conn, categories)
        pending = [c for c in categories if not state[c]["done"]]
        while pending:
            for category in list(pending):
                page = state[category]["next_page"]
                n_urls, n_new = self.page(category, page)
                done = n_urls == 0
                state[category] = {"next_page": page if done else page + 1, "done": done}
                save_backfill(self.conn, category, **state[category])
                if done:
                    pending.remove(category)
                    log.info("backfill %s: finished at page %d", category, page)
                elif page % 25 == 0:
                    log.info("backfill %s: page %d (%d new on it)", category, page, n_new)


def run(categories: list[str], max_pages: int, retention_days: int, delay_s: float, max_hours: float,
        cooldown_hours: float) -> int:
    conn = connect(config.DB_PATH)
    state = backfill_state(conn, categories)
    finished = last_finished(conn)
    if all(s["done"] for s in state.values()) and finished and \
            datetime.now(UTC) - finished < timedelta(hours=cooldown_hours):
        log.info("Skipped: backfill complete and the last run finished under %s h ago", cooldown_hours)
        conn.close()
        return 0

    text_conn = connect_text(config.TEXT_DB_PATH)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    fetcher = PoliteFetcher(delay_s)
    job = Run(conn, text_conn, fetcher, time.monotonic() + max_hours * 3600, config.PUSH_EVERY)
    status, note = "ok", ""
    try:
        for category in categories:
            job.fresh(category, max_pages)
        job.backfill(categories)
    except TimeUp:
        note = f"stopped at the {max_hours} h limit; the next run continues"
        log.info(note)
    except ScrapeBlocked as err:
        status, note = "blocked", str(err)
        log.error("STOPPED: the site blocked the scraper (%s). Not retrying.", err)
    except Exception as err:  # keep the run log even when something unexpected breaks
        status, note = "error", repr(err)
        log.exception("Run failed")

    pruned = prune(conn, retention_days, date.today())
    prune_descriptions(text_conn, config.DB_PATH)
    text_conn.close()
    total = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    log_run(conn, started_at=started, finished_at=datetime.now(UTC).isoformat(timespec="seconds"), status=status,
            new_listings=job.saved, pruned=pruned, requests=fetcher.requests_made, note=note)
    log.info("Done (%s): %d new, %d pruned, %d in database, %d requests", status, job.saved, pruned, total,
             fetcher.requests_made)
    conn.close()
    return 0 if status == "ok" else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="*", default=config.CATEGORIES, choices=config.CATEGORIES)
    parser.add_argument("--max-pages", type=int, default=config.MAX_FRESH_PAGES)
    parser.add_argument("--retention-days", type=int, default=config.RETENTION_DAYS)
    parser.add_argument("--delay", type=float, default=config.DELAY_S)
    parser.add_argument("--max-hours", type=float, default=config.MAX_HOURS)
    parser.add_argument("--cooldown-hours", type=float, default=config.COOLDOWN_HOURS)
    args = parser.parse_args()
    if args.delay < config.DELAY_S:
        parser.error(f"--delay must be at least {config.DELAY_S} seconds")

    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(config.LOG_DIR / f"scrape_{date.today().isoformat()}.log", encoding="utf-8")],
    )
    raise SystemExit(run(args.categories, args.max_pages, args.retention_days, args.delay, args.max_hours,
                         args.cooldown_hours))


if __name__ == "__main__":
    main()
