"""Daily link rechecking.

A role that disappears from a feed has not necessarily closed. Feeds drop rows
for all sorts of reasons, and a timeout or a 403 proves nothing at all. So a
role is only marked closed when the employer's own page or API says so:

  * HTTP 404 or 410 -- the posting is gone.
  * The page says in words that it is filled or no longer accepting applicants.

Anything else -- a timeout, a block, a redirect, an unreadable JavaScript shell
-- leaves the role listed, because the alternative is quietly hiding a job that
is still open.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import re

from .http import Client
from .textutil import html_to_text

CLOSED_WORDS = re.compile(
    r"(no longer accepting applications|this (?:job|position|posting|role) is "
    r"(?:no longer available|closed)|position (?:has been )?(?:filled|closed)|"
    r"applications are closed|we are no longer accepting|posting has (?:expired|closed)|"
    r"this (?:job|requisition) (?:has expired|is expired)|job not found)", re.I)

# Statuses that genuinely mean "not here any more". 403 and 429 are the site
# blocking an automated reader, which says nothing about the job.
GONE_STATUS = (404, 410)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_one(client: Client, role: dict[str, Any]) -> tuple[bool, str]:
    """Returns (confirmed_closed, note)."""
    url = role.get("url") or ""
    if not url:
        return False, "no link to check"
    if Client.is_blocked(url):
        return False, "host is on the never-request list, so it cannot be confirmed"

    resp = client.fetch(url, use_cache=False, timeout=12)
    if resp.status in GONE_STATUS:
        return True, f"employer page returned HTTP {resp.status}"
    if not resp.ok:
        # Could not reach it. That is not evidence of anything.
        return False, f"could not check ({resp.error or 'no response'})"

    text = html_to_text(resp.text)
    m = CLOSED_WORDS.search(text[:6000])
    if m:
        return True, f'page says "{m.group(0)}"'
    return False, "still reachable"


def recheck_missing(client: Client, previous: dict[str, dict[str, Any]],
                    current_ids: set[str], budget: int = 300,
                    workers: int = 10) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check roles that were listed yesterday but are absent from today's run.

    Returns (survivors, confirmed_closed). Survivors are kept on the site: a
    role missing from a feed is not a closed role until its own page says so.
    """
    missing = [r for r in previous.values() if r.get("id") not in current_ids
               and not r.get("closed")]
    # Oldest check first, so every role comes round in turn when there are more
    # than one day's budget.
    missing.sort(key=lambda r: r.get("last_checked") or "")
    batch, deferred = missing[:budget], missing[budget:]

    results: list[tuple[dict[str, Any], bool, str]] = []

    def job(role: dict[str, Any]) -> None:
        try:
            closed, note = check_one(client, role)
        except Exception as exc:
            closed, note = False, f"check failed ({type(exc).__name__})"
        results.append((role, closed, note))

    if batch:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(job, batch))

    survivors: list[dict[str, Any]] = []
    closed_rows: list[dict[str, Any]] = []
    for role, closed, note in results:
        if closed:
            closed_rows.append({**role, "closed": True, "closed_reason": note,
                                "last_checked": _now()})
        else:
            survivors.append({**role, "last_checked": _now(), "check_note": note})

    # Not reached today: still shown, still listed, just not yet rechecked.
    survivors.extend(deferred)
    return survivors, closed_rows
