"""Fit score, 0-100, from the profile. Transparent: every point has a reason."""
from __future__ import annotations

import re
from typing import Optional

from .config import Profile
from .eligibility import FRESHMAN_PROGRAM, OPEN
from .terms import Term, parse_term

_TERM_WEIGHT = {"Summer": 10.0, "Fall": 6.0, "Spring": 6.0, "Winter": 5.0}


def score(title: str, description: str, locations: list[str], term: str,
          remote: bool, eligibility: str, profile: Profile,
          target_year: int = 2027) -> tuple[int, list[str]]:
    blob = f"{title}\n{description[:6000]}".lower()
    points = 0.0
    reasons: list[str] = []

    # Interests, weighted, title matches count double.
    hit_interests: list[str] = []
    for keyword, weight in (profile.interests or {}).items():
        k = keyword.lower()
        if k in blob:
            mult = 2.0 if k in title.lower() else 1.0
            points += float(weight) * mult
            hit_interests.append(keyword)
    if hit_interests:
        reasons.append("Matches your interests: " + ", ".join(hit_interests[:5]))

    # Skills you already have.
    hit_skills = [s for s in (profile.skills or []) if s.lower() in blob]
    if hit_skills:
        points += 4.0 * min(len(hit_skills), 5)
        reasons.append("Uses your skills: " + ", ".join(hit_skills[:5]))

    # Prior experience the posting echoes.
    hit_exp = [e for e in (profile.experience_keywords or []) if e.lower() in blob]
    if hit_exp:
        points += 6.0 * min(len(hit_exp), 3)
        reasons.append("Echoes your experience: " + ", ".join(hit_exp[:3]))

    # Location.
    loc_blob = " ".join(locations or [])
    best_loc, best_pts = "", 0.0
    for place, boost in (profile.location_boosts or {}).items():
        if place.lower() in loc_blob.lower() and float(boost) > best_pts:
            best_loc, best_pts = place, float(boost)
    if best_pts:
        points += best_pts
        reasons.append(f"Preferred location: {best_loc}")
    if remote:
        points += float(profile.remote_boost or 0)
        reasons.append("Remote friendly")

    # Term.
    t: Optional[Term] = parse_term(term)
    if t:
        w = _TERM_WEIGHT.get(t.season, 4.0)
        if t.year == target_year:
            w += 4.0
        points += w
        reasons.append(f"{t} term")

    # Eligibility confidence.
    if eligibility == FRESHMAN_PROGRAM:
        points += 22.0
        reasons.append("Built for first-year students")
    elif eligibility == OPEN:
        points += 14.0
        reasons.append("Posting allows your class year")

    # 150 raw points maps to 100. Scores cluster 20-80 in practice.
    return max(0, min(100, round(points / 1.5))), reasons
