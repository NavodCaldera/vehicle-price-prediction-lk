"""Daily scrape of riyasewana.com: collect new listings in every vehicle category, then prune old ones.

For each category, read search pages 1, 2, ... and keep listing URLs not yet in the database. A category stops at
the first page with nothing new (everything after it was collected on an earlier day), or after --max-pages.
Then each new listing page is fetched, parsed and saved. Finally listings older than --retention-days are deleted.

A block (non-200, CAPTCHA, many removed ads in a row) stops the run at once; what was saved so far is kept.

Run from the project folder:
    python -m src.scraper.run_daily
    python -m src.scraper.run_daily --categories cars --max-pages 1      # quick test
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, date, datetime

from src.scraper import config
from src.scraper.fetch import ListingGone, PoliteFetcher, ScrapeBlocked
from src.scraper.parse import listing_number, parse_listing_page, parse_search_page
from src.scraper.store import (
    connect, connect_text, known_ids, log_run, prune, prune_descriptions, save_description, save_listing,
)

log = logging.getLogger("scraper")


def search_url(category: str, page: int) -> str:
    url = f"{config.BASE_URL}/search/{category}"
    return url if page == 1 else f"{url}?page={page}"


def new_urls_for_category(fetcher: PoliteFetcher, category: str, seen: set[str], max_pages: int) -> list[str]:
    found: list[str] = []
    for page in range(1, max_pages + 1):
        urls = parse_search_page(fetcher.get(search_url(category, page)))
        if not urls:
            break
        new = [u for u in urls if listing_number(u) not in seen]
        for u in new:
            seen.add(listing_number(u))
        found.extend(new)
        # Page 1 may hold only promoted (older) ads, so always read at least two pages.
        if not new and page > 1:
            break
    log.info("%s: %d new listings", category, len(found))
    return found


class TimeUp(Exception):
    """The run reached its time limit."""


def run(categories: list[str], max_pages: int, retention_days: int, delay_s: float, max_hours: float) -> int:
    conn = connect(config.DB_PATH)
    text_conn = connect_text(config.TEXT_DB_PATH)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    today = date.today()
    fetcher = PoliteFetcher(delay_s)
    seen = known_ids(conn)
    saved, status, note = 0, "ok", ""
    deadline = time.monotonic() + max_hours * 3600
    try:
        for category in categories:
            for i, url in enumerate(new_urls_for_category(fetcher, category, seen, max_pages), start=1):
                if time.monotonic() > deadline:
                    raise TimeUp
                try:
                    row = parse_listing_page(fetcher.get(url), url, category)
                except ListingGone:
                    continue
                if row:
                    save_listing(conn, row, today.isoformat())
                    save_description(text_conn, row["listing_id"], row["description"], today.isoformat())
                    saved += 1
                if i % 50 == 0:
                    log.info("  %s: %d listing pages done", category, i)
    except TimeUp:
        note = f"stopped at the {max_hours} h limit; the next run continues"
        log.info(note)
    except ScrapeBlocked as err:
        status, note = "blocked", str(err)
        log.error("STOPPED: the site blocked the scraper (%s). Not retrying.", err)
    except Exception as err:  # keep the run log even when something unexpected breaks
        status, note = "error", repr(err)
        log.exception("Run failed")

    pruned = prune(conn, retention_days, today)
    prune_descriptions(text_conn, config.DB_PATH)
    text_conn.close()
    total = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
    log_run(conn, started_at=started, finished_at=datetime.now(UTC).isoformat(timespec="seconds"), status=status,
            new_listings=saved, pruned=pruned, requests=fetcher.requests_made, note=note)
    log.info("Done (%s): %d new, %d pruned, %d in database, %d requests", status, saved, pruned, total,
             fetcher.requests_made)
    conn.close()
    return 0 if status == "ok" else 1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--categories", nargs="*", default=config.CATEGORIES, choices=config.CATEGORIES)
    parser.add_argument("--max-pages", type=int, default=config.MAX_PAGES_PER_CATEGORY)
    parser.add_argument("--retention-days", type=int, default=config.RETENTION_DAYS)
    parser.add_argument("--delay", type=float, default=config.DELAY_S)
    parser.add_argument("--max-hours", type=float, default=config.MAX_HOURS)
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
    raise SystemExit(run(args.categories, args.max_pages, args.retention_days, args.delay, args.max_hours))


if __name__ == "__main__":
    main()
