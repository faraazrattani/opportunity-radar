"""SimplifyJobs / vanshb03 internship listing feeds.

These feeds are useful but noisy. Observed on 2026-12-21:
  * `is_visible` is true on 100% of rows in both feeds, so it filters nothing.
  * ~72% of Simplify rows have active=false.
  * Terms include "N/A" and stale seasons (Summer 2026, Fall 2026).
  * vanshb03 carries a bare `season` with no year, and its `url` is a redirect
    shortener rather than the employer's own page.
So we re-derive the term and treat the flags as hints only.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from ..config import Profile, Settings
from ..http import Client
from ..models import Role, SourceResult
from ..terms import Term, parse_term, term_from_title
from .common import is_remote, iso, looks_like_internship

NAME = "github_feeds"


def _term_for(entry: dict[str, Any], settings: Settings) -> Term | None:
    raw_terms = entry.get("terms") or []
    if isinstance(raw_terms, str):
        raw_terms = [raw_terms]
    for value in raw_terms:
        t = parse_term(value)
        if t:
            return t

    # vanshb03: season with no year. Infer the year from the posting date --
    # a "Summer" role posted in late 2026 is the Summer 2027 cycle.
    season = entry.get("season")
    if season:
        posted = iso(entry.get("date_posted"))
        year = settings.target_year
        if posted:
            py, pm = int(posted[:4]), int(posted[5:7])
            s = str(season).lower()
            if s == "summer":
                year = py + 1 if pm >= 6 else py
            elif s == "fall":
                year = py if pm <= 8 else py + 1
            elif s in ("spring", "winter"):
                year = py + 1 if pm >= 6 else py
        return parse_term(f"{season} {year}")

    return term_from_title(entry.get("title", ""), settings.target_year)


def collect(client: Client, settings: Settings, profile: Profile) -> list[SourceResult]:
    results: list[SourceResult] = []
    accepted = set(settings.accepted_terms)
    today = date.today()

    for feed_name, url in settings.feed_urls():
        res = SourceResult(name=f"{NAME}:{feed_name}")
        data, resp = client.fetch_json(url, cache_seconds=3600)
        if data is None:
            res.ok, res.error = False, resp.error or "no data"
            results.append(res)
            continue
        if not isinstance(data, list):
            res.ok, res.error = False, "unexpected shape"
            results.append(res)
            continue

        res.raw_count = len(data)
        for entry in data:
            try:
                if not isinstance(entry, dict):
                    continue
                title = (entry.get("title") or "").strip()
                company = (entry.get("company_name") or "").strip()
                link = (entry.get("url") or "").strip()
                if not title or not company or not link:
                    continue
                if not looks_like_internship(title):
                    continue

                term = _term_for(entry, settings)
                if term is None or str(term) not in accepted:
                    continue

                posted = iso(entry.get("date_posted"))
                # Drop anything stale regardless of what the flags say.
                if posted:
                    age = (today - date.fromisoformat(posted)).days
                    if age > 400:
                        continue

                locations = [l for l in (entry.get("locations") or []) if l]
                roles_active = entry.get("active")
                role = Role(
                    title=title,
                    company=company,
                    url=link,
                    source=res.name,
                    locations=locations,
                    term=str(term),
                    remote=is_remote(locations),
                    date_posted=posted,
                    company_url=entry.get("company_url") or "",
                    category=entry.get("category") or "",
                )
                # active=false is a strong hint but not proof; the link checker
                # confirms closure later. We keep only active rows here.
                if roles_active is False:
                    continue
                res.roles.append(role)
            except Exception as exc:                      # one bad row never kills the feed
                res.error = f"row error: {type(exc).__name__}"
        results.append(res)
    return results
