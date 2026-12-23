"""Fetch the full description for a role whose feed gave us only a link.

Eligibility depends on reading the whole posting, so this matters more than
anything else in the pipeline. Where a link points at an ATS with a public API
we use that API rather than scraping rendered HTML -- it is more reliable and
gives clean text.
"""
from __future__ import annotations

import re
from typing import Optional

from .http import Client
from .models import Role
from .sources.common import clean_description, extract_deadline, extract_pay
from .textutil import html_to_text

_GREENHOUSE = re.compile(
    r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)"
    r".*?(?:jobs?/|gh_jid=)(\d+)", re.I)
_LEVER = re.compile(r"jobs\.(?:eu\.)?lever\.co/([A-Za-z0-9_-]+)/([0-9a-f-]{16,})", re.I)
_ASHBY = re.compile(r"jobs\.ashbyhq\.com/([A-Za-z0-9_.-]+)/([0-9a-f-]{16,})", re.I)

MIN_USEFUL = 350   # below this the page is almost certainly a JS shell

_UUIDISH = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}", re.I)
_LONG_ID = re.compile(r"\d{5,}")
_INDEX_PATHS = re.compile(
    r"/(careers?|jobs?|open[-_]roles?|openings?|opportunities|positions?|join[-_]us|"
    r"work[-_]with[-_]us|search|all[-_]jobs)/?$", re.I)


def looks_job_specific(url: str) -> bool:
    """True when a URL plausibly points at ONE posting rather than a careers index.

    A redirect that lands on a company's generic "open roles" page must never be
    read as a job description: its text would mislabel an unrelated role.
    """
    if not url:
        return False
    low = url.lower().split("?")[0].split("#")[0]
    if _UUIDISH.search(low) or _LONG_ID.search(low):
        return True
    if _INDEX_PATHS.search(low):
        return False
    tail = low.rstrip("/").rsplit("/", 1)[-1]
    return tail.count("-") >= 2 or tail.count("_") >= 2


def _greenhouse_api(client: Client, board: str, job_id: str) -> Optional[str]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs/{job_id}"
    data, _ = client.fetch_json(url)
    if isinstance(data, dict) and data.get("content"):
        return clean_description(data["content"])
    return None


def _lever_api(client: Client, company: str, job_id: str) -> Optional[str]:
    url = f"https://api.lever.co/v0/postings/{company}/{job_id}"
    data, _ = client.fetch_json(url)
    if isinstance(data, dict):
        parts = [data.get("descriptionPlain") or data.get("description") or "",
                 data.get("additionalPlain") or data.get("additional") or ""]
        for lst in data.get("lists") or []:
            parts.append(f"{lst.get('text','')} {lst.get('content','')}")
        text = clean_description(" ".join(p for p in parts if p))
        return text or None
    return None


def _ashby_api(client: Client, company: str, job_id: str) -> Optional[str]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{company}"
    data, _ = client.fetch_json(url)
    if isinstance(data, dict):
        for job in data.get("jobs", []) or []:
            if job_id in str(job.get("jobUrl", "")) or job_id == str(job.get("id", "")):
                return clean_description(
                    job.get("descriptionHtml") or job.get("descriptionPlain") or "")
    return None


def fetch_description(client: Client, url: str) -> tuple[str, bool, str, str]:
    """Returns (text, fetched_ok, note, resolved_url).

    resolved_url is the employer's own page where an aggregator link redirected
    to one, so the Apply button can point at the real application page.
    """
    if not url:
        return "", False, "no url", url

    target = url
    # Aggregator redirect: resolve it first so we land on the employer's page.
    if any(h in url.lower() for h in ("simplify.jobs", "vansh.nyc")):
        resp = client.fetch(url)
        if resp.ok and resp.url:
            target = resp.url
            if resp.text and len(html_to_text(resp.text)) >= MIN_USEFUL and \
                    not any(h in target.lower() for h in ("simplify.jobs", "vansh.nyc")):
                pass
        else:
            return "", False, resp.error or "redirect failed", target

    m = _GREENHOUSE.search(target)
    if m:
        text = _greenhouse_api(client, m.group(1), m.group(2))
        if text and len(text) >= MIN_USEFUL:
            return text, True, "greenhouse api", target
    m = _LEVER.search(target)
    if m:
        text = _lever_api(client, m.group(1), m.group(2))
        if text and len(text) >= MIN_USEFUL:
            return text, True, "lever api", target
    m = _ASHBY.search(target)
    if m:
        text = _ashby_api(client, m.group(1), m.group(2))
        if text and len(text) >= MIN_USEFUL:
            return text, True, "ashby api", target

    if not looks_job_specific(target):
        return "", False, "redirect landed on a careers index, not a posting", target

    resp = client.fetch(target, timeout=12)
    if not resp.ok:
        return "", False, resp.error or "fetch failed", target
    text = html_to_text(resp.text)
    if len(text) < MIN_USEFUL:
        return text, False, "page too short (likely JS-rendered)", target
    return text, True, "html", target


def enrich(client: Client, role: Role) -> Role:
    if role.description_fetched and len(role.description_text) >= MIN_USEFUL:
        return role
    text, ok, note, resolved = fetch_description(client, role.url)
    role.description_text = text or role.description_text
    role.description_fetched = ok
    # Point Apply at the employer's own page rather than an aggregator redirect.
    if resolved and resolved != role.url and not any(
            h in resolved.lower() for h in ("simplify.jobs", "vansh.nyc")):
        role.url = resolved
    if ok:
        if not role.pay:
            role.pay = extract_pay(text)
        if not role.deadline:
            role.deadline = extract_deadline(text)
    return role
