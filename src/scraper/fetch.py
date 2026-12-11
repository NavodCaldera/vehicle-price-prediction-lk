"""Polite HTTP: one request at a time, fixed delay, honest User-Agent, stop on any block."""

from __future__ import annotations

import time

import requests

from src.scraper.config import BASE_URL, DELAY_S, DISALLOWED_PATHS, TIMEOUT_S, USER_AGENT


class ScrapeBlocked(RuntimeError):
    """The site refused us (non-200 status or CAPTCHA). The run stops; we never work around a block."""


class ListingGone(RuntimeError):
    """A listing answered 404/410: the ad was removed after it appeared on the search page."""


class PoliteFetcher:
    def __init__(self, delay_s: float = DELAY_S):
        self.delay_s = delay_s
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self._last = 0.0
        self.requests_made = 0
        self.gone_streak = 0

    def get(self, url: str) -> str:
        path = url.split("riyasewana.com", 1)[-1]
        if not url.startswith(BASE_URL) or any(path.startswith(p) for p in DISALLOWED_PATHS):
            raise ValueError(f"refusing to fetch {url}")

        wait = self.delay_s - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        response = self.session.get(url, timeout=TIMEOUT_S)
        self._last = time.monotonic()
        self.requests_made += 1

        if response.status_code in (404, 410) and "/buy/" in url:
            self.gone_streak += 1
            if self.gone_streak >= 5:
                raise ScrapeBlocked(f"{self.gone_streak} listings in a row answered {response.status_code}")
            raise ListingGone(url)
        if response.status_code != 200:
            raise ScrapeBlocked(f"HTTP {response.status_code} for {url}")
        if "captcha" in response.text.lower():
            raise ScrapeBlocked(f"CAPTCHA page for {url}")
        self.gone_streak = 0
        return response.text
