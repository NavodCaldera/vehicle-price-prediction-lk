from datetime import date

from src.scraper.parse import (
    listing_number, parse_int, parse_listing_page, parse_posted_date, parse_price, parse_search_page, scrub_text,
)
from src.scraper.store import connect, connect_text, known_ids, prune, prune_descriptions, save_description, save_listing

SEARCH = """<ul>
<li class="v-card"><div class="v-card-title"><a href="https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157">x</a></div></li>
<li class="v-card"><div class="v-card-title"><a href="//riyasewana.com/buy/toyota-aqua-sale-colombo-12790001">y</a></div></li>
<li class="v-card"><div class="v-card-title"><a href="https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157">dup</a></div></li>
</ul>"""

DETAIL = """<div class="detail-card">
<div class="detail-row"><span class="detail-label">Location</span><span class="detail-value">Nittambuwa</span></div>
<div class="detail-row"><span class="detail-label">Year</span><span class="detail-value">2013</span></div>
<div class="detail-row"><span class="detail-label">Mileage</span><span class="detail-value">23,178 km</span></div>
<div class="detail-row"><span class="detail-label">Make</span><span class="detail-value">Honda</span></div>
<div class="detail-row"><span class="detail-label">Model</span><span class="detail-value">Jade</span></div>
<div class="detail-row"><span class="detail-label">Engine (cc)</span><span class="detail-value">250</span></div>
<div class="detail-row"><span class="detail-label">Start Type</span><span class="detail-value">Electric Start</span></div>
<div class="detail-row"><span class="detail-label">Condition</span><span class="detail-value">Registered (Used)</span></div>
<div class="detail-row"><span class="detail-label">Ad Date</span><span class="detail-value">2026 Dec 10, 10:48 pm</span></div>
</div>
<div class="price-card"><span class="price-amount">Rs. 1,050,000</span></div>
<div class="more-card"><div class="more-card-body">Call 0771234567 or a@b.com. Plate CAB-1234. Negotiable</div></div>"""


def test_search_page_unique_urls():
    urls = parse_search_page(SEARCH)
    assert urls == ["https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157",
                    "https://riyasewana.com/buy/toyota-aqua-sale-colombo-12790001"]
    assert listing_number(urls[0]) == "12803157"


def test_listing_page_motorcycle():
    row = parse_listing_page(DETAIL, "https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157", "motorcycles")
    assert row["make"] == "Honda" and row["model"] == "Jade" and row["yom"] == 2013
    assert row["mileage_km"] == 23178 and row["engine_cc"] == 250 and row["price_lkr"] == 1_050_000
    assert row["posted_at"] == "2026-12-10" and row["condition"] == "registered" and row["is_negotiable"] == 1
    assert row["extra"] == {"Start Type": "Electric Start"}
    assert "Negotiable" in row["description"]
    assert "0771234567" not in str(row) and "a@b.com" not in str(row) and "CAB-1234" not in str(row)


def test_not_a_listing():
    assert parse_listing_page("<html></html>", "https://riyasewana.com/buy/x-1", "cars") is None


def test_number_parsers():
    assert parse_price("72.5 lakhs") == 7_250_000
    assert parse_price("Rs. 7.25M") == 7_250_000
    assert parse_price("Negotiable") is None
    assert parse_int("0") is None
    assert parse_posted_date("bad") is None
    assert scrub_text("price 7,500,000") == "price 7,500,000"


def test_store_dedupe_and_prune(tmp_path):
    conn = connect(tmp_path / "t.sqlite")
    row = parse_listing_page(DETAIL, "https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157", "motorcycles")
    save_listing(conn, row, "2026-12-11")
    save_listing(conn, {**row, "listing_id": "1", "posted_at": "2026-08-01"}, "2026-12-11")
    assert known_ids(conn) == {"12803157", "1"}
    assert prune(conn, 90, date(2026, 12, 11)) == 1
    assert known_ids(conn) == {"12803157"}


def test_description_never_in_public_db_and_pruned(tmp_path):
    db, text_db = tmp_path / "t.sqlite", tmp_path / "text.sqlite"
    conn, text = connect(db), connect_text(text_db)
    row = parse_listing_page(DETAIL, "https://riyasewana.com/buy/honda-jade-sale-nittambuwa-12803157", "motorcycles")
    save_listing(conn, row, "2026-12-11")
    save_description(text, row["listing_id"], row["description"], "2026-12-11")
    save_description(text, "gone", "old ad", "2026-08-01")
    cols = [c[1] for c in conn.execute("PRAGMA table_info(listings)")]
    assert "description" not in cols
    assert prune_descriptions(text, db) == 1
    assert [r[0] for r in text.execute("SELECT listing_id FROM descriptions")] == ["12803157"]
