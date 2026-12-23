"""Collect, label, score and write the data files.

Source isolation is the rule: every source is wrapped, and a source that fails
keeps its previous data and is flagged rather than wiping good rows.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .category import OTHER, primary_category, tabs_for
from .config import DATA_DIR, Profile, Settings, load_companies
from .dedupe import dedupe
from .eligibility import NOT_ELIGIBLE, classify
from .enrich import enrich
from .fit import score
from .http import Client
from .models import Company, Role, SourceResult
from .recheck import recheck_missing
from .sources import boards, github_feeds, sec_funds, startups
from .terms import parse_term
from .textutil import shorten

ROLES_FILE = "roles.json"
STATUS_FILE = "status.json"
REJECT_FILE = "not_eligible_log.json"
COMPANY_FILE = "companies.json"
CLOSED_FILE = "closed_log.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _load_previous(filename: str = ROLES_FILE,
                   key: str = "roles") -> dict[str, dict[str, Any]]:
    path = DATA_DIR / filename
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {r["id"]: r for r in data.get(key, []) if r.get("id")}


def collect_all(client: Client, settings: Settings, profile: Profile,
                companies: Optional[list[dict[str, Any]]] = None) -> list[SourceResult]:
    results: list[SourceResult] = []

    try:
        results.extend(github_feeds.collect(client, settings, profile))
    except Exception as exc:
        results.append(SourceResult("github_feeds", ok=False,
                                    error=f"{type(exc).__name__}: {exc}"))

    comps = companies if companies is not None else load_companies()
    try:
        results.extend(boards.collect(client, settings, profile, comps))
    except Exception as exc:
        results.append(SourceResult("boards", ok=False,
                                    error=f"{type(exc).__name__}: {exc}"))

    return results


def collect_companies(client: Client, settings: Settings) -> list[SourceResult]:
    """The directory sources: robotics startups and small funds."""
    results: list[SourceResult] = []
    for label, fn in (("startups", lambda: startups.collect(client, settings)),
                      ("sec_adv", lambda: sec_funds.collect(client, settings))):
        try:
            results.extend(fn())
        except Exception as exc:
            results.append(SourceResult(label, ok=False,
                                        error=f"{type(exc).__name__}: {exc}"))
    return results


def route_companies(client: Client, directory: list[Company], roles: list[Role],
                    lookups: int = 150) -> None:
    """Decide how to approach each company, and in what order.

    Apply beats email beats an introduction, because an open role is a door that
    is already unlocked. An address is only looked up when there is no role --
    that is the only case where it changes what the card tells you to do.
    """
    from .models import _norm_company

    by_company: dict[str, list[Role]] = {}
    for role in roles:
        by_company.setdefault(_norm_company(role.company), []).append(role)

    needs_lookup: list[Company] = []
    for company in directory:
        matches = by_company.get(_norm_company(company.name), [])
        if matches:
            matches.sort(key=lambda r: -r.fit)
            company.route = "apply"
            company.open_role_ids = [r.id for r in matches[:4]]
            company.careers_url = matches[0].url
            company.route_reason = (
                f"{len(matches)} open role{'s' if len(matches) > 1 else ''} already on "
                f"this site. Apply to those first.")
            continue
        if company.website:
            needs_lookup.append(company)

    def lookup(company: Company) -> None:
        try:
            company.contact_email = startups.find_published_email(client, company)
        except Exception:
            company.contact_email = ""

    # Budget per kind. Pooled, the startups used it all and not one fund was
    # ever looked up, so every fund card said "no published address" without
    # anything having been checked.
    batch: list[Company] = []
    for kind in ("startup", "fund"):
        batch.extend([c for c in needs_lookup if c.kind == kind][:lookups])
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(lookup, batch))

    for company in directory:
        if company.route == "apply":
            continue
        if company.contact_email:
            company.route = "email"
            company.route_reason = ("No posting right now, but they publish this address "
                                    "on their own site.")
        else:
            company.route = "intro"
            company.route_reason = ("No posting and no published address. Use their contact "
                                    "form, or ask someone you know for an introduction.")


def _enrich_many(client: Client, roles: list[Role], workers: int = 12) -> None:
    def job(role: Role) -> None:
        try:
            enrich(client, role)
        except Exception:
            role.description_fetched = False

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(job, roles))


def label_and_score(roles: list[Role], profile: Profile, settings: Settings) -> None:
    for role in roles:
        term = parse_term(role.term)
        verdict = classify(
            role.description_text,
            term,
            graduation_year=profile.graduation_year,
            graduation_month=profile.graduation_month,
            enrollment_fall_year=profile.enrollment_fall_year,
            title=role.title,
            fetched=role.description_fetched,
        )
        role.eligibility = verdict.label
        role.eligibility_text = verdict.label_text
        role.eligibility_evidence = verdict.evidence
        role.eligibility_reason = verdict.reason
        role.standing = verdict.standing
        role.badges = verdict.badges

        role.tabs = tabs_for(role.title, role.description_text, role.category)
        role.category = primary_category(role.tabs)
        role.fit, role.fit_reasons = score(
            role.title, role.description_text, role.locations, role.term,
            role.remote, role.eligibility, profile, settings.target_year)
        role.last_checked = _now()
        role.summary = _plain_summary(role)


# A failed fetch often leaves behind a JS shell or an API envelope rather than
# prose -- a Workday link returns {"widget":"redirect",...}. None of that is a
# description, and showing it on a card would be worse than showing nothing.
_NOT_PROSE = re.compile(r"[{}<>]|\b(function|var |const |widget|externalSpa)\b")

# Signals that a sentence describes the job rather than the company. The first
# long line of a posting is usually "About <company>" marketing, which tells the
# reader nothing about the work.
_ABOUT_THE_ROLE = re.compile(
    r"\b(you['’]?ll|you will|you would|as an? intern|intern(?:s|ship)? will|"
    r"in this (?:role|internship|position)|the intern|this internship|"
    r"we['’]?re looking for|we are looking for|will work on|"
    r"responsib|your role|the role)", re.I)


def _plain_summary(role: Role) -> str:
    """A short, plain-English line. Derived from the posting, never invented."""
    if not role.description_fetched:
        return ""
    text = (role.description_text or "").strip()
    if not text or _NOT_PROSE.search(text[:200]):
        return ""
    best = ""
    for line in text.split("\n"):
        line = line.strip()
        if not (60 <= len(line) <= 400) or line.endswith(":") \
                or _NOT_PROSE.search(line) or line.count(" ") < 8:
            continue
        # The first long line is usually "About <company>" boilerplate. Prefer a
        # line that actually describes the work before falling back to it.
        if _ABOUT_THE_ROLE.search(line):
            return shorten(line, 240)
        if not best:
            best = line
    return shorten(best, 240) if best else ""


def run(max_enrich: int = 0, companies: Optional[list[dict[str, Any]]] = None,
        write: bool = True) -> dict[str, Any]:
    settings = Settings.load()
    profile = Profile.load()
    client = Client(settings)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    previous = _load_previous()
    results = collect_all(client, settings, profile, companies)

    all_roles: list[Role] = []
    for res in results:
        all_roles.extend(res.roles)

    roles, dup_removed = dedupe(all_roles)

    need = [r for r in roles if not r.description_fetched]
    if max_enrich:
        need.sort(key=lambda r: (0 if r.remote else 1, -len(r.locations)))
        need = need[:max_enrich]
    _enrich_many(client, need)

    label_and_score(roles, profile, settings)

    today = date.today().isoformat()
    for role in roles:
        prior = previous.get(role.id)
        role.date_first_seen = (prior or {}).get("date_first_seen") or role.date_posted or today

    # The directory: robotics startups and small funds. Collected after roles so
    # that routing can see which companies already have an open posting.
    company_results = collect_companies(client, settings)
    directory: list[Company] = []
    seen_ids: set[str] = set()
    for res in company_results:
        for company in res.companies:
            if company.id not in seen_ids:
                seen_ids.add(company.id)
                directory.append(company)
    results.extend(company_results)

    off_topic = [r for r in roles if r.category == OTHER]
    on_topic = [r for r in roles if r.category != OTHER]
    eligible = [r for r in on_topic if r.eligibility != NOT_ELIGIBLE]
    rejected = [r for r in on_topic if r.eligibility == NOT_ELIGIBLE]

    # Roles listed yesterday that no source returned today. Absence from a feed
    # is not proof of a closed job, so each is checked against the employer's
    # own page and only dropped when that page confirms it.
    current_ids = {r.id for r in eligible}
    survivors, closed_rows = recheck_missing(client, previous, current_ids)
    prev_closed = _load_previous(CLOSED_FILE, "roles")
    kept_ids = current_ids | {r.get("id") for r in survivors}
    closed_rows.extend(r for r in prev_closed.values() if r.get("id") not in kept_ids)

    route_companies(client, directory, eligible)
    # A previously seen company keeps its original first-seen date.
    prev_companies = _load_previous(COMPANY_FILE, "companies")
    for company in directory:
        prior = prev_companies.get(company.id)
        if prior and prior.get("date_first_seen"):
            company.date_first_seen = prior["date_first_seen"]
    startup_rows = [c for c in directory if c.kind == "startup"]
    fund_rows = [c for c in directory if c.kind == "fund"]

    status = {
        "generated_at": _now(),
        "target_year": settings.target_year,
        "counts": {
            "collected": len(all_roles),
            "after_dedupe": len(roles),
            "duplicates_removed": dup_removed,
            "off_topic_dropped": len(off_topic),
            "shown": len(eligible),
            "not_eligible": len(rejected),
            "startups": len(startup_rows),
            "small_funds": len(fund_rows),
            "still_listed_from_before": len(survivors),
            "confirmed_closed": len(closed_rows),
        },
        "sources": [r.to_dict() for r in results],
        "failed_sources": [r.name for r in results if not r.ok],
    }

    if write:
        (DATA_DIR / ROLES_FILE).write_text(json.dumps(
            {"generated_at": status["generated_at"],
             "roles": [r.to_dict() for r in eligible] + survivors},
            indent=1), encoding="utf-8")
        (DATA_DIR / CLOSED_FILE).write_text(json.dumps(
            {"generated_at": status["generated_at"], "roles": closed_rows},
            indent=1), encoding="utf-8")
        (DATA_DIR / REJECT_FILE).write_text(json.dumps(
            {"generated_at": status["generated_at"],
             "roles": [{"title": r.title, "company": r.company, "url": r.url,
                        "term": r.term, "reason": r.eligibility_reason,
                        "evidence": r.eligibility_evidence} for r in rejected]},
            indent=1), encoding="utf-8")
        # A source that failed keeps its previous rows rather than publishing an
        # empty directory -- an empty tab would read as "nothing exists".
        payload = [c.to_dict() for c in directory]
        if not payload and prev_companies:
            payload = list(prev_companies.values())
        (DATA_DIR / COMPANY_FILE).write_text(json.dumps(
            {"generated_at": status["generated_at"], "companies": payload},
            indent=1), encoding="utf-8")
        (DATA_DIR / STATUS_FILE).write_text(json.dumps(status, indent=1), encoding="utf-8")

    status["_roles"] = roles
    return status
