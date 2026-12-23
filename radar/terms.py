"""Term parsing and class-standing maths.

A role's term decides which class year the student would be in, so the same
posting text can be eligible for one term and not another.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

SEASONS = ("Spring", "Summer", "Fall", "Winter")
_TERM_RE = re.compile(r"\b(spring|summer|fall|autumn|winter)\b[\s,'’-]*(\d{4}|\d{2})\b", re.I)
# Many employers write the year first: "2027 Summer Intern". Without this the
# term is never found and the role is dropped as out of cycle.
_TERM_RE_REV = re.compile(r"\b(\d{4})[\s,'\u2019-]*(spring|summer|fall|autumn|winter)\b", re.I)
_YEAR_ONLY = re.compile(r"\b(20\d{2})\b")

STANDING_NAMES = {1: "freshman", 2: "sophomore", 3: "junior", 4: "senior", 5: "fifth-year"}


@dataclass(frozen=True)
class Term:
    season: str
    year: int

    def __str__(self) -> str:
        return f"{self.season} {self.year}"


def parse_term(value: Optional[str]) -> Optional[Term]:
    if not value:
        return None
    m = _TERM_RE.search(value)
    if m:
        season_raw, year_raw = m.group(1), m.group(2)
    else:
        m = _TERM_RE_REV.search(value)
        if not m:
            return None
        season_raw, year_raw = m.group(2), m.group(1)
    season = season_raw.title()
    if season == "Autumn":
        season = "Fall"
    year = int(year_raw)
    if year < 100:
        year += 2000
    if not 2020 <= year <= 2040:
        return None
    return Term(season, year)


def term_from_title(title: str, fallback_year: Optional[int] = None) -> Optional[Term]:
    t = parse_term(title)
    if t:
        return t
    if fallback_year:
        low = (title or "").lower()
        for season in ("spring", "summer", "fall", "autumn", "winter"):
            if re.search(rf"\b{season}\b", low):
                s = "Fall" if season == "autumn" else season.title()
                return Term(s, fallback_year)
    return None


def academic_year_index(term: Term, enrollment_fall_year: int) -> int:
    """Which year of study the student is in during that term. 1 = freshman year."""
    if term.season == "Fall":
        return term.year - enrollment_fall_year + 1
    if term.season in ("Spring", "Winter"):
        return term.year - enrollment_fall_year
    # Summer sits after an academic year: the student is "rising" into the next
    # level, which is (years completed + 1) -- the same number as that Fall.
    return term.year - enrollment_fall_year + 1


def standing_for_term(term: Optional[Term], enrollment_fall_year: int) -> Optional[int]:
    """Class standing level (1-4) the student holds for a role in that term.

    For summer terms this is the level they are *rising into*, which is how
    employers describe summer interns ("rising sophomore").
    """
    if term is None:
        return None
    idx = academic_year_index(term, enrollment_fall_year)
    if idx < 1 or idx > 6:
        return None
    return idx


def standing_label(term: Optional[Term], enrollment_fall_year: int) -> str:
    level = standing_for_term(term, enrollment_fall_year)
    if level is None:
        return "unknown"
    name = STANDING_NAMES.get(level, f"year {level}")
    return f"rising {name}" if term and term.season == "Summer" else name
