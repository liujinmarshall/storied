"""Polite HTTP client for Wikimedia: User-Agent, Retry-After backoff, optional OAuth token.

Wikimedia rate limits (2026): anonymous ~500 req/hour, OAuth-authenticated
bots ~10,000 req/hour. Set WIKIMEDIA_TOKEN to an OAuth 2 access token to get
the higher limit. Set WIKI_CONTACT to a URL or address for the User-Agent, as
Wikimedia's policy asks.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("HistoryNearby/0.1 ({contact}; personal non-commercial project)".format(contact=os.environ["WIKI_CONTACT"])
      if os.environ.get("WIKI_CONTACT") else "HistoryNearby/0.1 (personal non-commercial project)")


def _sleep_loud(seconds: float) -> None:
    """Sleeps, printing a line every minute so a long Retry-After never looks like a hang."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        time.sleep(min(60, left))
        if end - time.monotonic() > 1:
            print(f"  ... {end - time.monotonic():.0f}s left", flush=True)


class Http:
    def __init__(self, min_interval: float | None = None):
        self.token = os.environ.get("WIKIMEDIA_TOKEN")
        # Anonymous: 500/h => one call every 7.2 s. Authenticated: 10k/h => 0.36 s.
        if min_interval is None:
            min_interval = 0.4 if self.token else 7.5
        self.min_interval = min_interval
        self._last = 0.0

    def get_json(self, url: str, params: dict | None = None, *, accept: str = "application/json",
                 throttle: bool = True, max_tries: int = 8) -> dict:
        if params:
            url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        headers = {"User-Agent": UA, "Accept": accept}
        if self.token and "wikipedia.org" in url:
            headers["Authorization"] = f"Bearer {self.token}"
        delay = 5.0
        for attempt in range(max_tries):
            if throttle:
                wait = self._last + self.min_interval - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
            self._last = time.monotonic()
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504):
                    ra = e.headers.get("Retry-After")
                    sleep = float(ra) + 5 if ra and ra.isdigit() else delay
                    print(f"  HTTP {e.code}, waiting {sleep:.0f}s (try {attempt + 1}/{max_tries})", flush=True)
                    _sleep_loud(sleep)
                    delay = min(delay * 2, 300)
                    continue
                raise
            except (urllib.error.URLError, TimeoutError) as e:
                print(f"  network error {e}, waiting {delay:.0f}s")
                time.sleep(delay)
                delay = min(delay * 2, 300)
        raise RuntimeError(f"giving up on {url[:120]}")
