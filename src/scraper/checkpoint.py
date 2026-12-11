"""Commit and push the public database to GitHub during a run, so progress is never only on the laptop."""

from __future__ import annotations

import logging
import subprocess

from src.scraper.config import DB_PATH, PROJECT_ROOT

log = logging.getLogger("scraper")


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=120)


def push_database(message: str) -> bool:
    """Commit data/listings.sqlite (only that file) and push. Never raises: a failed push is retried next time."""
    try:
        rel = DB_PATH.relative_to(PROJECT_ROOT).as_posix()
        _git("add", rel)
        if _git("diff", "--cached", "--quiet", "--", rel).returncode == 0:
            return True  # nothing new
        commit = _git("commit", "-m", message, "--", rel)
        if commit.returncode != 0:
            log.warning("checkpoint commit failed: %s", commit.stderr.strip()[:200])
            return False
        if _git("push", "-q").returncode != 0:
            _git("pull", "--rebase", "--autostash", "-q")  # someone else pushed first
            if _git("push", "-q").returncode != 0:
                log.warning("checkpoint push failed; will retry at the next checkpoint")
                return False
        return True
    except Exception as err:  # git missing, timeout, ...: never stop the scrape for this
        log.warning("checkpoint failed: %r", err)
        return False
