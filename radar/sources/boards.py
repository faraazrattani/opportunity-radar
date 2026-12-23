"""Greenhouse, Lever and Ashby public job-board APIs.

All three are published by the companies themselves and need no login. Each
company is fetched independently: a 404 on one board is recorded and skipped.
"""
from __future__ import annotations

from typing import Any, Callable

from ..config import Profile, Settings
from ..http import Client
from ..models import Role, SourceResult
from ..terms import parse_term, term_from_title
from .common import (clean_description, extract_deadline, extract_pay, is_remote, iso,
                     looks_like_internship)

GREENHOUSE = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
LEVER = "https://api.lever.co/v0/postings/{slug}?mode=json"
ASHBY = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


def _greenhouse(data: Any) -> list[dict[str, Any]]:
    out = []
    for job in (data or {}).get("jobs", []) or []:
        loc = job.get("location") or {}
        offices = [o.get("name") for o in (job.get("offices") or []) if o.get("name")]
        locations = [loc.get("name")] if loc.get("name") else offices
        out.append({
            "title": job.get("title", ""),
            "url": job.get("absolute_url", ""),
            "locations": [l for l in locations if l],
            "description": job.get("content", "") or "",
            "posted": job.get("first_published") or job.get("updated_at") or "",
        })
    return out


def _lever(data: Any) -> list[dict[str, Any]]:
    out = []
    for job in data or []:
        cats = job.get("categories") or {}
        locations = [cats.get("location")] if cats.get("location") else []
        body = " ".join(filter(None, [
            job.get("descriptionPlain") or job.get("description") or "",
            job.get("additionalPlain") or job.get("additional") or "",
            " ".join((l.get("text", "") + " " + str(l.get("content", "")))
                     for l in (job.get("lists") or [])),
        ]))
        out.append({
            "title": job.get("text", ""),
            "url": job.get("hostedUrl") or job.get("applyUrl") or "",
            "locations": [l for l in locations if l],
            "description": body,
            "posted": job.get("createdAt") or "",
        })
    return out


def _ashby(data: Any) -> list[dict[str, Any]]:
    out = []
    for job in (data or {}).get("jobs", []) or []:
        locations = [job.get("location")] if job.get("location") else []
        for sec in job.get("secondaryLocations") or []:
            if sec.get("location"):
                locations.append(sec["location"])
        out.append({
            "title": job.get("title", ""),
            "url": job.get("jobUrl") or job.get("applyUrl") or "",
            "locations": [l for l in locations if l],
            "description": job.get("descriptionHtml") or job.get("descriptionPlain") or "",
            "posted": job.get("publishedAt") or "",
        })
    return out


ADAPTERS: dict[str, tuple[str, Callable[[Any], list[dict[str, Any]]]]] = {
    "greenhouse": (GREENHOUSE, _greenhouse),
    "lever": (LEVER, _lever),
    "ashby": (ASHBY, _ashby),
}


def fetch_board(client: Client, provider: str, slug: str) -> tuple[list[dict[str, Any]] | None, str]:
    if provider not in ADAPTERS:
        return None, f"unknown provider {provider}"
    template, parse = ADAPTERS[provider]
    data, resp = client.fetch_json(template.format(slug=slug))
    if data is None:
        return None, resp.error or "no data"
    try:
        return parse(data), ""
    except Exception as exc:
        return None, f"parse error: {type(exc).__name__}"


def collect(client: Client, settings: Settings, profile: Profile,
            companies: list[dict[str, Any]]) -> list[SourceResult]:
    results: list[SourceResult] = []
    accepted = set(settings.accepted_terms)

    for entry in companies:
        provider = (entry.get("provider") or "").lower()
        slug = entry.get("slug") or ""
        display = entry.get("name") or slug
        res = SourceResult(name=f"{provider}:{slug}")
        jobs, err = fetch_board(client, provider, slug)
        if jobs is None:
            res.ok, res.error = False, err
            results.append(res)
            continue

        res.raw_count = len(jobs)
        for job in jobs:
            try:
                title = (job.get("title") or "").strip()
                if not title or not looks_like_internship(title):
                    continue
                desc = clean_description(job.get("description", ""))
                term = term_from_title(title) or parse_term(desc[:4000])
                if term is None or str(term) not in accepted:
                    continue
                locations = [l for l in job.get("locations", []) if l]
                res.roles.append(Role(
                    title=title,
                    company=display,
                    url=job.get("url", ""),
                    source=res.name,
                    locations=locations,
                    term=str(term),
                    remote=is_remote(locations),
                    pay=extract_pay(desc),
                    deadline=extract_deadline(desc),
                    date_posted=iso(job.get("posted")),
                    description_text=desc,
                    description_fetched=bool(desc),
                    category=entry.get("category", ""),
                    company_url=entry.get("website", ""),
                ))
            except Exception as exc:
                res.error = f"row error: {type(exc).__name__}"
        results.append(res)
    return results
