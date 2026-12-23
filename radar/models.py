"""Role and source-result models."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


def _norm(value: str) -> str:
    value = (value or "").lower()
    value = re.sub(r"\b(intern|internship|co[-\s]?op|program|summer|fall|spring|winter|"
                   r"20\d{2}|student|undergraduate|undergrad)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _norm_company(value: str) -> str:
    value = (value or "").lower()
    value = re.sub(r"\b(inc|llc|ltd|corp|corporation|co|company|technologies|technology|"
                   r"labs|lab|group|holdings|capital management)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def _norm_location(locations: list[str]) -> str:
    if not locations:
        return ""
    first = locations[0].lower()
    first = re.sub(r"[^a-z0-9]+", " ", first)
    return " ".join(first.split())


@dataclass
class Role:
    title: str
    company: str
    url: str
    source: str
    locations: list[str] = field(default_factory=list)
    term: str = ""
    category: str = ""
    tabs: list[str] = field(default_factory=list)
    remote: bool = False
    pay: str = ""
    deadline: str = ""            # only ever set from text the posting states
    date_posted: str = ""
    date_first_seen: str = ""
    description_text: str = ""
    summary: str = ""
    eligibility: str = "check_first"
    eligibility_text: str = "Check first"
    eligibility_evidence: str = ""
    eligibility_reason: str = ""
    standing: str = ""
    badges: list[str] = field(default_factory=list)
    fit: int = 0
    fit_reasons: list[str] = field(default_factory=list)
    description_fetched: bool = False
    company_url: str = ""
    last_checked: str = ""
    closed: bool = False

    @property
    def dedupe_key(self) -> str:
        """Employer + title + location + term, not the URL -- the same role is
        often posted on several boards under different links."""
        raw = "|".join([
            _norm_company(self.company), _norm(self.title),
            _norm_location(self.locations), (self.term or "").lower(),
        ])
        return hashlib.sha256(raw.encode()).hexdigest()[:20]

    @property
    def id(self) -> str:
        return hashlib.sha256(f"{self.dedupe_key}|{self.url}".encode()).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["id"] = self.id
        d["dedupe_key"] = self.dedupe_key
        d.pop("description_text", None)   # never shipped to the site
        return d


@dataclass
class SourceResult:
    name: str
    ok: bool = True
    roles: list[Role] = field(default_factory=list)
    error: str = ""
    checked_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    raw_count: int = 0
    companies: list["Company"] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "ok": self.ok, "error": self.error,
                "checked_at": self.checked_at, "raw_count": self.raw_count,
                "kept_count": len(self.roles) or len(self.companies)}


@dataclass
class Company:
    """A directory entry: a robotics startup, or a small fund worth contacting.

    Separate from Role because these are not job postings. They are companies to
    approach, and the point of the card is how to approach them.
    """
    name: str
    kind: str                      # "startup" or "fund"
    website: str = ""
    city: str = ""
    what: str = ""                 # what they build, or what they appear to invest in
    team_size: int = 0
    stage: str = ""                # YC stage, or "Strategy unconfirmed" style note
    careers_url: str = ""
    contact_email: str = ""        # only ever an address published on their own site
    route: str = ""                # "apply" | "email" | "intro"
    route_reason: str = ""
    open_role_ids: list[str] = field(default_factory=list)
    aum: str = ""                  # funds only, from Form ADV
    strategy_confirmed: bool = False
    tags: list[str] = field(default_factory=list)
    source: str = ""
    why_fit: str = ""
    date_first_seen: str = ""

    @property
    def id(self) -> str:
        key = f"{self.kind}|{_norm_company(self.name)}"
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["id"] = self.id
        return d
