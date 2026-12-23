"""Robotics startup directory.

Not job postings -- companies to approach, with a suggested route for each.

Sources, each isolated so one failing never empties the tab:
  * yc-oss, the community JSON mirror of the Y Combinator company directory.
  * Hacker News "Who is hiring" threads, through the public Algolia API.
  * Robotics investors' own public portfolio pages, listed in settings.yaml.

Contact addresses are only ever taken from a company's own website, and only
role-based ones (careers@, info@). Individuals' addresses are never collected.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterable

from ..config import Settings
from ..http import Client
from ..models import Company, SourceResult
from ..textutil import html_to_text, shorten

YC_TAGS = ("robotics", "hard-tech", "drones", "autonomous-driving", "manufacturing")
YC_URL = "https://yc-oss.github.io/api/tags/{tag}.json"
HN_THREADS = "https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&hitsPerPage=6"
HN_ITEM = "https://hn.algolia.com/api/v1/items/{id}"

_ROBOTICS_WORDS = re.compile(
    r"\b(robot\w*|mechatronic\w*|autonom\w+|drone|uav|manipulat\w+|actuator|"
    r"embedded|firmware|hardware|motion\s+control|cnc|machine\s+vision|lidar|"
    r"warehouse\s+automation|industrial\s+automation|humanoid|exoskeleton|"
    r"self[-\s]?driving|perception|slam|motor|gripper|factory|fabrication)", re.I)

# Role-based addresses only. A personal address is never collected, even when a
# company publishes one.
_GENERIC_MAILBOX = re.compile(
    r"\b(careers?|jobs?|recruit\w*|hiring|internships?|info|hello|hi|contact|team|"
    r"people|talent|work|apply|general|inquiries|enquiries|support|admin|office)\b", re.I)
_MAILTO = re.compile(r"mailto:([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})", re.I)
_BARE_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")

# For Hacker News the broad vocabulary is too loose: "embedded" or "hardware"
# appears in plenty of pure-software posts, and those would pad the tab. A post
# has to name something unmistakably robotic.
_ROBOTICS_CORE = re.compile(
    r"\b(robot\w*|mechatronic\w*|drone|uav|humanoid|exoskeleton|autonomous\s+"
    r"(?:vehicle|driving|system|mobile)|self[-\s]?driving\s+(?:car|vehicle|truck|fleet)|lidar|manipulat(?:or|ion)|"
    r"actuator|gripper|warehouse\s+automation|industrial\s+automation|"
    r"motion\s+control|machine\s+vision)", re.I)

_US_HINT = re.compile(
    r"\b(USA|United States|CA|NY|MA|WA|TX|CO|MI|PA|IL|Remote|San Francisco|New York|"
    r"Boston|Seattle|Austin|Pittsburgh|Denver|Los Angeles|Chicago|Detroit)\b")


def _looks_robotics(*fields: str) -> bool:
    return bool(_ROBOTICS_WORDS.search(" ".join(f or "" for f in fields)))


def _city(raw: str) -> str:
    """First location only. YC packs several into one comma-joined string."""
    if not raw:
        return ""
    first = raw.split(";")[0].strip()
    parts = [p.strip() for p in first.split(",")]
    return ", ".join(parts[:2]) if parts else first


def _yc(client: Client, today: str) -> list[Company]:
    seen: dict[str, Company] = {}
    for tag in YC_TAGS:
        data, resp = client.fetch_json(YC_URL.format(tag=tag))
        if not resp.ok or not isinstance(data, list):
            continue
        for row in data:
            if not isinstance(row, dict):
                continue
            if (row.get("status") or "").lower() != "active":
                continue
            name = (row.get("name") or "").strip()
            if not name:
                continue
            blurb = row.get("one_liner") or ""
            longer = row.get("long_description") or ""
            tags = [str(t) for t in (row.get("tags") or [])]
            if not _looks_robotics(name, blurb, longer, " ".join(tags),
                                   row.get("subindustry") or ""):
                continue
            key = name.lower()
            if key in seen:
                continue
            seen[key] = Company(
                name=name, kind="startup",
                website=(row.get("website") or "").strip(),
                city=_city(row.get("all_locations") or ""),
                what=shorten(blurb or longer, 220),
                team_size=int(row.get("team_size") or 0),
                stage=(row.get("stage") or "").strip(),
                tags=tags[:6],
                source="yc",
                date_first_seen=today,
                why_fit=("Hiring now" if row.get("isHiring") else "") or "",
            )
            if row.get("batch"):
                seen[key].tags.insert(0, "YC " + str(row["batch"]))
    return list(seen.values())


def _hn(client: Client, today: str, max_threads: int = 2) -> list[Company]:
    """Robotics posts in the current "Who is hiring" threads.

    Each top-level comment is one employer. We keep the company name and the
    link they posted, nothing more -- the comment text is untrusted and is only
    ever used to decide whether the post is about robotics.
    """
    data, resp = client.fetch_json(HN_THREADS)
    if not resp.ok or not isinstance(data, dict):
        return []
    threads = [h for h in data.get("hits", [])
               if "who is hiring" in (h.get("title") or "").lower()][:max_threads]

    out: dict[str, Company] = {}
    for thread in threads:
        item, resp = client.fetch_json(HN_ITEM.format(id=thread.get("objectID")))
        if not resp.ok or not isinstance(item, dict):
            continue
        for child in item.get("children") or []:
            raw = child.get("text") or ""
            if not raw:
                continue
            # The robotics word has to be in the headline -- the "Company |
            # Roles | Location" line, which HN comments put before the first
            # paragraph. Searching the whole post matched companies that merely
            # mention robots in passing (PostHog, Scorecard).
            headline = html_to_text(re.split(r"<p>", raw, 1)[0]).strip()
            headline = headline.split("\n")[0][:300]
            if not _ROBOTICS_CORE.search(headline):
                continue
            text = html_to_text(raw)
            if not _US_HINT.search(text[:400]) and "remote" not in text[:400].lower():
                continue
            # Convention in these threads: the first line is
            # "Company | Role | Location | ...".
            head = headline
            name = head.split("|")[0]
            # Posts that skip the pipe convention run the whole pitch together:
            # "Acme Is Hiring: AI Engineers, Full-Stack...". Cut at the verb.
            name = re.split(r"\b(?:is|are)\s+hiring\b|[:–—]|\s+-\s+", name, 1,
                            flags=re.I)[0]
            name = re.sub(r"\s*\(.*?\)\s*$", "", name).strip(" *_-–—•:")
            # A company name is short. Anything longer is a sentence, not a name.
            if not (2 <= len(name) <= 40) or len(name.split()) > 4:
                continue
            link = ""
            m = re.search(r"https?://[^\s\"'<>)]+", raw)
            if m:
                link = m.group(0).rstrip(".,")
            key = name.lower()
            if key in out:
                continue
            out[key] = Company(
                name=name, kind="startup", website=link,
                what=shorten(head, 200), source="hn",
                tags=["Hacker News " + str(thread.get("title", ""))[-14:].strip("() ")],
                date_first_seen=today,
                why_fit="Posted that they are hiring this month.",
            )
    return list(out.values())


def _portfolios(client: Client, settings: Settings, today: str) -> list[Company]:
    """Investor portfolio pages listed in settings.yaml.

    These are ordinary HTML pages with no API, so this is deliberately shallow:
    it records that an investor backs a company, and nothing is invented when a
    page cannot be parsed.
    """
    out: dict[str, Company] = {}
    for entry in settings.investor_portfolios or []:
        if not entry.get("enabled", True):
            continue
        url = entry.get("url") or ""
        resp = client.fetch(url)
        if not resp.ok or not resp.text:
            continue
        # Outbound links to company sites, which is how these pages are built.
        for m in re.finditer(r'href="(https?://[^"]+)"[^>]*>([^<]{2,60})</a>', resp.text):
            href, label = m.group(1), html_to_text(m.group(2)).strip()
            host = re.sub(r"^https?://(www\.)?", "", href).split("/")[0]
            if not label or host.endswith(tuple(entry.get("ignore_hosts") or [])):
                continue
            if any(s in host for s in ("twitter", "linkedin", "youtube", "facebook",
                                       "instagram", "medium", "github", "crunchbase")):
                continue
            key = label.lower()
            if key in out or len(label) < 3:
                continue
            out[key] = Company(
                name=label, kind="startup", website=f"https://{host}",
                what="", source="portfolio:" + (entry.get("name") or host),
                tags=[entry.get("name") or host], date_first_seen=today,
                why_fit=f"In {entry.get('name') or 'an investor'}'s public portfolio.",
            )
    return list(out.values())


def find_published_email(client: Client, company: Company) -> str:
    """A role-based address the company publishes on its own site, or "".

    Never a personal address, never a guess. If the site cannot be read, the
    card falls back to a contact form or an introduction.
    """
    if not company.website:
        return ""
    # Two pages, short timeout. Walking four paths on every company meant 600
    # requests, most of them waiting out a timeout on a site that no longer
    # resolves, and the run never finished.
    for path in ("", "/contact"):
        resp = client.fetch(company.website.rstrip("/") + path, timeout=6)
        if not resp.ok or not resp.text:
            # A dead homepage means a dead site: do not try the second path.
            return ""
        found = _MAILTO.findall(resp.text) + _BARE_EMAIL.findall(html_to_text(resp.text))
        for addr in found:
            mailbox = addr.split("@")[0]
            if _GENERIC_MAILBOX.fullmatch(mailbox):
                if not re.search(r"\.(png|jpg|svg|gif|webp)$", addr, re.I):
                    return addr.lower()
    return ""


def collect(client: Client, settings: Settings) -> list[SourceResult]:
    today = date.today().isoformat()
    results: list[SourceResult] = []

    for name, fn in (("startups:yc", lambda: _yc(client, today)),
                     ("startups:hn", lambda: _hn(client, today)),
                     ("startups:portfolios", lambda: _portfolios(client, settings, today))):
        try:
            rows = fn()
            res = SourceResult(name, ok=True, raw_count=len(rows))
            res.companies = rows
            results.append(res)
        except Exception as exc:
            results.append(SourceResult(name, ok=False,
                                        error=f"{type(exc).__name__}: {exc}"))
    return results
