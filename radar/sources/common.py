"""Shared helpers for board adapters."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from ..textutil import html_to_text

INTERN_RE = re.compile(
    r"\b(intern|internship|co[-\s]?op|coop|summer analyst|summer associate|"
    r"industrial placement|placement student|apprentice|fellowship|fellow|"
    r"undergraduate (?:program|research)|reu|trainee|work experience|insight|"
    r"discovery program|spring (?:week|insight))\b", re.I)

EXCLUDE_RE = re.compile(
    r"\b(full[-\s]?time only|new\s?grad|graduate programme|staff|principal|"
    r"senior|sr\.|lead|manager|director|vp |head of|architect|"
    r"ph\.?d (?:intern(?:ship)?)? only)\b", re.I)

REMOTE_RE = re.compile(r"\b(remote|work from home|distributed|anywhere)\b", re.I)


def looks_like_internship(title: str) -> bool:
    return bool(INTERN_RE.search(title or ""))


def iso(ts: Any) -> str:
    """Normalise epoch seconds/millis or an ISO string to an ISO date string."""
    if ts in (None, "", 0):
        return ""
    if isinstance(ts, (int, float)):
        if ts > 1e11:
            ts = ts / 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        except (OSError, OverflowError, ValueError):
            return ""
    text = str(ts)
    m = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else ""


def is_remote(locations: list[str]) -> bool:
    return any(REMOTE_RE.search(loc or "") for loc in locations)


PAY_RE = re.compile(
    r"(\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?\s?(?:-|to|–|—)\s?\$?\s?"
    r"\d{1,3}(?:,\d{3})*(?:\.\d{2})?"
    r"(?:\s?(?:per|/|an?\s)\s?(?:hour|hr|week|wk|month|mo|year|yr|annum))?"
    r"|\$\s?\d{1,3}(?:,\d{3})*(?:\.\d\d)?\s?(?:per|/)\s?(?:hour|hr|week|wk|month|mo|year|yr))",
    re.I)


def extract_pay(text: str) -> str:
    m = PAY_RE.search(text or "")
    return m.group(0).strip() if m else ""


DEADLINE_RE = re.compile(
    r"(?:application[s]?\s+(?:are\s+)?(?:due|close[sd]?|deadline)|deadline(?:\s+to\s+apply)?"
    r"|apply\s+by|closes?\s+on|last\s+day\s+to\s+apply|submit\s+by)"
    r"[^.\n]{0,40}?\b((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}"
    r"(?:,?\s+20\d{2})?|\d{1,2}/\d{1,2}/\d{2,4}|20\d{2}-\d{2}-\d{2})", re.I)


def extract_deadline(text: str) -> str:
    """Only returns a deadline the posting actually states. Never estimated."""
    m = DEADLINE_RE.search(text or "")
    return m.group(1).strip().rstrip(".") if m else ""


def clean_description(raw: str) -> str:
    return html_to_text(raw or "")
