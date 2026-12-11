"""Turn riyasewana search pages and listing pages into plain data.

Vehicle facts go to the public database. The description, scrubbed of phone numbers, emails, links and number plates,
is returned separately and saved only in a local, unpublished file (for the text-feature experiment).
Seller names are never stored.
"""

from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

# --- Search pages ----------------------------------------------------------------------------------------------------

_ID_RE = re.compile(r"-(\d+)/?$")


def listing_number(url: str) -> str:
    """The site's listing number at the end of a /buy/ URL."""
    match = _ID_RE.search(url)
    if not match:
        raise ValueError(f"no listing number in {url}")
    return match.group(1)


def parse_search_page(html: str) -> list[str]:
    """Unique listing URLs on one search page, in page order."""
    soup = BeautifulSoup(html, "html.parser")
    urls: list[str] = []
    for link in soup.select("li.v-card .v-card-title a[href]"):
        href = link["href"]
        if href.startswith("//"):
            href = "https:" + href
        if "/buy/" in href and _ID_RE.search(href) and href not in urls:
            urls.append(href)
    return urls


# --- Number and text helpers -----------------------------------------------------------------------------------------

_NUMBER = r"(\d+(?:[.,]\d+)*)"
_LAKH_RE = re.compile(_NUMBER + r"\s*(?:lakhs?|lks?|l)\b", re.IGNORECASE)
_MILLION_RE = re.compile(_NUMBER + r"\s*(?:m|mn|mil|million)\b", re.IGNORECASE)


def parse_price(text: str | None) -> int | None:
    """'Rs. 7,500,000' / '72.5 lakhs' / '7.25M' -> rupees; 'Negotiable' or empty -> None."""
    if not text:
        return None
    if match := _LAKH_RE.search(text):
        return round(float(match.group(1).replace(",", "")) * 100_000)
    if match := _MILLION_RE.search(text):
        return round(float(match.group(1).replace(",", "")) * 1_000_000)
    digits = re.sub(r"[^\d]", "", text)
    return int(digits) if digits else None


def parse_int(text: str | None) -> int | None:
    """'23,178 km' -> 23178; '1500cc' -> 1500; '0' or empty -> None."""
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits and int(digits) > 0 else None


def parse_posted_date(text: str | None) -> str | None:
    """'2026 Dec 10, 10:48 pm' -> '2026-12-10'."""
    if not text:
        return None
    try:
        return datetime.strptime(text.split(",")[0].strip(), "%Y %b %d").date().isoformat()
    except ValueError:
        return None


def condition(text: str | None) -> str:
    value = (text or "").lower()
    if "unregistered" in value or "recondition" in value:
        return "unregistered"
    if "brand new" in value:
        return "brand_new"
    if "registered" in value or "used" in value:
        return "registered"
    return "unknown"


_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?94[\s-]?|0)\d(?:[\s-]?\d){7,9}(?!\d)")
_PLATE_RE = re.compile(r"\b(?:[A-Z]{2}\s)?[A-Z]{2,3}[\s-]?\d{4}\b|\b[a-z]{2,3}\d{4}\b")


def scrub_text(text: str) -> str:
    """Remove emails, links, phone numbers and number plates from free text."""
    for pattern in (_EMAIL_RE, _PLATE_RE, _URL_RE, _PHONE_RE):
        text = pattern.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


# --- Listing pages ---------------------------------------------------------------------------------------------------

# Labels turned into their own columns; every other label goes into `extra` (they differ by vehicle type).
_KNOWN = {"Make", "Model", "Year", "Mileage", "Engine (cc)", "Fuel Type", "Gear", "Condition", "Location", "Ad Date"}
# Never stored, even in `extra`.
_PRIVATE = {"Contact", "Phone", "Posted by", "Seller", "Name", "Email"}


def parse_listing_page(html: str, url: str, category: str) -> dict | None:
    """One listing page -> one row. None when the page is not a vehicle listing."""
    soup = BeautifulSoup(html, "html.parser")
    fields: dict[str, str] = {}
    for row in soup.select(".detail-card .detail-row"):
        label, value = row.select_one(".detail-label"), row.select_one(".detail-value")
        if label and value:
            fields[label.get_text(strip=True)] = value.get_text(" ", strip=True)
    if "Make" not in fields or "Model" not in fields:
        return None

    price_node = soup.select_one(".price-card .price-amount")
    price_text = price_node.get_text(" ", strip=True) if price_node else ""
    body = soup.select_one(".more-card .more-card-body")
    description = scrub_text(body.get_text(" ", strip=True)) if body else ""  # local file only, never published
    options = [chip.get_text(strip=True) for chip in soup.select(".option-chip")]
    extra = {k: v for k, v in fields.items() if k not in _KNOWN and k not in _PRIVATE}

    return {
        "listing_id": listing_number(url),
        "category": category,
        "make": fields["Make"].strip(),
        "model": fields["Model"].strip(),
        "yom": parse_int(fields.get("Year")),
        "mileage_km": parse_int(fields.get("Mileage")),
        "engine_cc": parse_int(fields.get("Engine (cc)")),
        "fuel_type": (fields.get("Fuel Type") or "").strip().lower() or None,
        "transmission": (fields.get("Gear") or "").strip().lower() or None,
        "condition": condition(fields.get("Condition")),
        "town": (fields.get("Location") or "").strip() or None,
        "price_lkr": parse_price(price_text),
        "is_negotiable": int("negotiable" in (price_text + " " + description).lower()),
        "posted_at": parse_posted_date(fields.get("Ad Date")),
        "options": "|".join(options),
        "description": description,
        "extra": extra,
    }
