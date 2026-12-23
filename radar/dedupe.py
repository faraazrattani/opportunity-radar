"""Collapse duplicates on employer + title + location + term, not URL."""
from __future__ import annotations

import re
from typing import Iterable

from .models import Role

_ATS_HOSTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "myworkdayjobs.com",
              "icims.com", "smartrecruiters.com", "workable.com", "jobvite.com",
              "taleo.net", "successfactors.com", "bamboohr.com")
_AGGREGATORS = ("simplify.jobs", "go.vansh.nyc", "vansh.nyc", "linkedin.com",
                "indeed.com", "ziprecruiter.com", "glassdoor.com", "google.com")


def _link_rank(url: str) -> int:
    """Lower is better. Prefer the employer's own careers page, then its ATS,
    and only fall back to an aggregator redirect."""
    low = (url or "").lower()
    if any(h in low for h in _AGGREGATORS):
        return 2
    if any(h in low for h in _ATS_HOSTS):
        return 1
    return 0


def _quality(role: Role) -> tuple:
    """Sort key: best link first, then richest record."""
    return (
        _link_rank(role.url),
        0 if role.description_fetched else 1,
        -len(role.description_text or ""),
        0 if role.deadline else 1,
        0 if role.pay else 1,
        -len(role.locations),
    )


def dedupe(roles: Iterable[Role]) -> tuple[list[Role], int]:
    buckets: dict[str, list[Role]] = {}
    for role in roles:
        buckets.setdefault(role.dedupe_key, []).append(role)

    kept: list[Role] = []
    removed = 0
    for group in buckets.values():
        group.sort(key=_quality)
        winner = group[0]
        # Merge useful fields from the losers rather than throwing them away.
        for other in group[1:]:
            removed += 1
            if not winner.pay and other.pay:
                winner.pay = other.pay
            if not winner.deadline and other.deadline:
                winner.deadline = other.deadline
            if not winner.date_posted and other.date_posted:
                winner.date_posted = other.date_posted
            if not winner.description_fetched and other.description_fetched:
                winner.description_text = other.description_text
                winner.description_fetched = True
            for loc in other.locations:
                if loc not in winner.locations:
                    winner.locations.append(loc)
        kept.append(winner)
    return kept, removed
