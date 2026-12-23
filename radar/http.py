"""Shared HTTP client: one user agent, rate limiting, on-disk cache, retries.

Every network read in the project goes through fetch()/fetch_json() so a single
source can never hammer a host or take the whole run down.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import requests

from .config import CACHE_DIR, Settings

_LAST_HIT: dict[str, float] = {}
_THROTTLE_LOCK = threading.Lock()


@dataclass
class Response:
    ok: bool
    status: int
    text: str
    url: str
    error: str = ""
    from_cache: bool = False
    content: bytes = b""      # set only for binary fetches (gzipped bulk data)


class Client:
    def __init__(self, settings: Optional[Settings] = None, contact: str = ""):
        s = settings or Settings.load()
        cfg = s.http or {}
        ua = cfg.get("user_agent", "OpportunityRadar/1.0")
        if contact:
            ua = f"{ua} {contact}"
        self.user_agent = ua
        self.timeout = float(cfg.get("timeout", 25))
        self.rate_limit = float(cfg.get("rate_limit_seconds", 0.7))
        self.cache_seconds = float(cfg.get("cache_hours", 20)) * 3600
        self.fail_cache_seconds = float(cfg.get("fail_cache_hours", 12)) * 3600
        self.max_retries = int(cfg.get("max_retries", 2))
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": self.user_agent, "Accept": "application/json, text/html;q=0.9"}
        )
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, url: str) -> Path:
        return CACHE_DIR / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".cache")

    def _fail_path(self, url: str) -> Path:
        return CACHE_DIR / (hashlib.sha256(url.encode()).hexdigest()[:32] + ".fail")

    # A permanent "not here" is worth remembering for a day; a timeout or a
    # rate limit might simply be this host having a bad minute, so it expires
    # quickly and gets another chance tomorrow.
    _HARD_TTL_HOURS = 24
    _SOFT_TTL_HOURS = 3

    def _recent_failure(self, url: str) -> Optional[str]:
        """Negative cache. Thousands of postings sit on JS-only or blocking hosts;
        without this the daily run spends most of its time re-timing-out on them."""
        path = self._fail_path(url)
        if not path.exists():
            return None
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            return None
        error, _, ttl_text = raw.partition("\x00")
        try:
            ttl = float(ttl_text)
        except ValueError:
            ttl = self.fail_cache_seconds
        if (time.time() - path.stat().st_mtime) < ttl:
            return error or "cached failure"
        return None

    def _record_failure(self, url: str, error: str, status: int = 0) -> None:
        permanent = status in (400, 401, 403, 404, 405, 410, 451)
        hours = self._HARD_TTL_HOURS if permanent else self._SOFT_TTL_HOURS
        try:
            self._fail_path(url).write_text(
                f"{error[:200]}\x00{hours * 3600}", encoding="utf-8")
        except OSError:
            pass

    def _throttle(self, url: str) -> None:
        """One request per host per rate_limit window, safe across threads."""
        host = urlparse(url).netloc
        while True:
            with _THROTTLE_LOCK:
                now = time.time()
                wait = self.rate_limit - (now - _LAST_HIT.get(host, 0.0))
                if wait <= 0:
                    _LAST_HIT[host] = now
                    return
            time.sleep(min(wait, 1.0))

    # Hosts this project must never request. LinkedIn, Indeed and Handshake are
    # off limits by instruction: crawling them risks the user's accounts, the
    # school Handshake account included. The block lives here, at the one place
    # every request passes through, so no source module can reach them even by
    # following a link it found in someone else's data.
    # Matched on whole host labels, not as a substring: "linkedin.com",
    # "uk.indeed.com" and the malformed "www.linkedin" that turns up in SEC
    # filings are all blocked, while "notlinkedin.com" is not.
    BLOCKED_LABELS = (
        "linkedin", "lnkd", "indeed", "joinhandshake", "handshake",
        "glassdoor", "ziprecruiter",
    )

    @classmethod
    def is_blocked(cls, url: str) -> bool:
        host = urlparse(url).netloc.lower().split(":")[0]
        if host.startswith("www."):
            host = host[4:]
        return any(label in cls.BLOCKED_LABELS for label in host.split("."))

    def fetch(self, url: str, use_cache: bool = True, cache_seconds: Optional[float] = None,
              timeout: Optional[float] = None, headers: Optional[dict] = None,
              binary: bool = False) -> Response:
        """headers override the session's for this request only -- the SEC needs
        its own User-Agent. binary returns raw bytes for gzipped bulk files."""
        if self.is_blocked(url):
            return Response(False, 0, "", url,
                            error="host is on the never-request list")
        ttl = self.cache_seconds if cache_seconds is None else cache_seconds
        path = self._cache_path(url)
        if binary:
            path = path.with_suffix(".bin")
        if use_cache and path.exists() and (time.time() - path.stat().st_mtime) < ttl:
            try:
                if binary:
                    return Response(True, 200, "", url, from_cache=True,
                                    content=path.read_bytes())
                return Response(True, 200, path.read_text(encoding="utf-8"), url, from_cache=True)
            except OSError:
                pass
        if use_cache:
            cached_err = self._recent_failure(url)
            if cached_err:
                return Response(False, 0, "", url, error=cached_err, from_cache=True)

        last_err, last_status = "", 0
        for attempt in range(self.max_retries + 1):
            self._throttle(url)
            try:
                r = self.session.get(url, timeout=timeout or self.timeout,
                                     allow_redirects=True, headers=headers)
                last_status = r.status_code
                if r.status_code == 200:
                    if binary:
                        if use_cache:
                            try:
                                path.write_bytes(r.content)
                            except OSError:
                                pass
                        return Response(True, 200, "", r.url, content=r.content)
                    if use_cache:
                        try:
                            path.write_text(r.text, encoding="utf-8")
                        except OSError:
                            pass
                    return Response(True, 200, r.text, r.url)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                err = f"HTTP {r.status_code}"
                if use_cache:
                    self._record_failure(url, err, r.status_code)
                return Response(False, r.status_code, r.text[:500], r.url, error=err)
            except requests.RequestException as exc:
                last_err = type(exc).__name__
                # One quick retry only. Retrying timeouts three times with
                # backoff is what made the run take 45 minutes; never retrying
                # them cost real description coverage. One cheap retry is the
                # balance, and the negative cache keeps repeat runs fast.
                if attempt < 1:
                    time.sleep(0.5)
                    continue
                break
        err = last_err or f"HTTP {last_status}"
        if use_cache:
            self._record_failure(url, err)
        return Response(False, last_status, "", url, error=err)

    def fetch_json(self, url: str, **kw: Any) -> tuple[Optional[Any], Response]:
        resp = self.fetch(url, **kw)
        if not resp.ok:
            return None, resp
        try:
            return json.loads(resp.text), resp
        except json.JSONDecodeError as exc:
            resp.ok = False
            resp.error = f"bad JSON: {exc.msg}"
            return None, resp
