"""Rule-based eligibility labelling.

Reads the full posting text and returns one of four labels plus the short phrase
from the posting that justified it. Costs nothing to run; an optional LLM pass
can be layered on top for ambiguous cases only.

Guiding rules from the brief:
  * "Preferred" is never "required" -> soft signals land in CHECK_FIRST.
  * A missing or unfetchable description is CHECK_FIRST, never OPEN.
  * Class year is computed from the role's term, so "rising junior" is a match
    for Summer 2028 and an exclusion for Summer 2027.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .terms import STANDING_NAMES, Term, standing_for_term, standing_label
from .textutil import sentences, shorten, shorten_around

FRESHMAN_PROGRAM = "freshman_program"
OPEN = "open"
CHECK_FIRST = "check_first"
NOT_ELIGIBLE = "not_eligible"

LABEL_TEXT = {
    FRESHMAN_PROGRAM: "Freshman program",
    OPEN: "Open to you",
    CHECK_FIRST: "Check first",
    NOT_ELIGIBLE: "Not eligible",
}

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9, "october": 10,
    "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}

# --- signal vocabularies -------------------------------------------------

_SOFT = re.compile(
    r"\b(preferr?ed|preference|prefer|ideally|nice to have|a plus|bonus|desired|"
    r"we favou?r|strong(?:ly)? prefer|not required|encouraged but)\b", re.I)

_NEGATED_RESTRICTION = re.compile(
    r"\b(no|not|without|regardless of|any)\b[^.]{0,40}\b"
    r"(class year|year of study|graduation (?:year|date)|academic level|"
    r"grade level|restriction)", re.I)

_ALL_UNDERGRAD = re.compile(
    r"("
    r"all\s+(?:undergraduate|undergrad)s?(?:\s+students)?"
    r"|any\s+(?:undergraduate|undergrad)(?:\s+student)?"
    r"|(?:undergraduate|undergrad)\s+students?\s+of\s+(?:all|any)\s+(?:class\s+)?years?"
    r"|all\s+class\s+years?"
    r"|any\s+class\s+year"
    r"|all\s+(?:academic\s+)?years?\s+(?:are\s+)?welcome"
    r"|students?\s+of\s+all\s+(?:class\s+)?years?"
    r"|open\s+to\s+all\s+(?:undergraduate|undergrad|students)"
    r"|regardless\s+of\s+(?:class\s+year|year\s+of\s+study|graduation)"
    r"|all\s+majors\s+and\s+class\s+years?"
    r"|first[-\s]?year\s+through\s+(?:senior|fourth)"
    r")", re.I)

# Explicit first-year / underclass targeting. Every alternative is word-bounded:
# an unanchored "freshmen" matches inside "refreshments", which produced false
# Freshman-program labels on postings that only mentioned free snacks.
_FRESHMAN_STRONG = re.compile(
    r"\b("
    r"first[-\s]?years?\s+(?:student|undergrad|only|and|or|applicant)"
    r"|freshman|freshmen"
    r"|underclassmen|underclass\s+students?"
    r"|first[-\s]?\s?and\s+second[-\s]?years?"
    r"|first[-\s]?year\s+and\s+sophomore"
    r"|open\s+to\s+first[-\s]?years?"
    r"|current\s+first[-\s]?year"
    r")", re.I)   # leading \b only: a trailing one would reject "first-year students"

# "Rising sophomore" only signals a first-year programme when the posting is not
# simply listing every class year ("rising sophomore, junior or senior").
_FRESHMAN_WEAK = re.compile(r"\brising\s+sophomores?\b", re.I)
_UPPER_LEVELS = re.compile(r"\b(juniors?|seniors?|third[-\s]?years?|fourth[-\s]?years?)\b", re.I)

# Freshman ... senior in one sentence: every class year listed, so the mention of
# freshmen carries no special targeting.
# "MBA" in a job title is never incidental: it marks a graduate business
# internship. Word-bounded so it cannot match inside another word.
_MBA_TITLE = re.compile(r"\bmba\b", re.I)

_ALL_YEARS_LIST = re.compile(r"\b(seniors?|fourth[-\s]?years?)\b", re.I)

# Enrolment in an undergraduate degree. This allows any undergraduate, so it is
# an inclusion -- but it says nothing about class year, so unlike an explicit
# "all class years" it must not override a stated class-year requirement.
_UNDERGRAD_ENROLLED = re.compile(
    r"("
    r"(?:currently\s+)?(?:enrolled\s+in|pursuing|working\s+toward(?:s)?|completing)"
    r"[^.]{0,30}?\b(?:bachelor'?s?|undergraduate|b\.?s\.?|b\.?a\.?|bs/ba|ba/bs|"
    r"four[-\s]year|4[-\s]year)\b[^.]{0,20}?(?:degree|program|studies|university|college)"
    r"|(?:currently\s+)?(?:enrolled|matriculated)\s+(?:as\s+)?(?:a\s+)?full[-\s]time"
    r"[^.]{0,30}?\bundergraduate\b"
    r"|(?:must\s+be\s+)?(?:an?\s+)?(?:currently\s+)?enrolled\s+undergraduate"
    r"|undergraduate\s+students?\s+(?:currently\s+)?enrolled"
    r"|pursuing\s+(?:a\s+)?(?:bachelor'?s?|undergraduate)"
    r")", re.I)

# Hard class-year requirements. group 'levels' captured separately below.
_STANDING_WORDS = r"(freshman|freshmen|first[-\s]?years?|sophomores?|juniors?|seniors?|" \
                  r"second[-\s]?years?|third[-\s]?years?|fourth[-\s]?years?|" \
                  r"penultimate|final[-\s]?year|graduating)"

_CLASS_REQ = re.compile(
    r"(?:must\s+be|should\s+be|required\s+to\s+be|are\s+you\s+a|seeking|looking\s+for|"
    r"open\s+to|available\s+(?:to|for)|eligib\w+\s*(?:candidates?)?[^.]{0,20}?|"
    r"candidates?\s+(?:must|should)|applicants?\s+(?:must|should)|you\s+are\s+a|"
    r"currently\s+a|enrolled\s+as\s+a|rising)\b[^.]{0,60}?\b"
    + _STANDING_WORDS, re.I)

_STANDING_NOUN = re.compile(
    r"\b(junior|senior|sophomore|freshman)\s+(?:or\s+\w+\s+)?standing\b", re.I)

_LEVEL_FROM_WORD = {
    "freshman": 1, "freshmen": 1, "first-year": 1, "first year": 1, "firstyear": 1,
    "sophomore": 2, "sophomores": 2, "second-year": 2, "second year": 2,
    "junior": 3, "juniors": 3, "third-year": 3, "third year": 3,
    "senior": 4, "seniors": 4, "fourth-year": 4, "fourth year": 4,
}

_GRAD_ONLY = re.compile(
    r"("
    r"ph\.?\s?d\.?\s+(?:students?\s+)?only"
    r"|only\s+ph\.?\s?d"
    r"|(?:master'?s?|ms|m\.s\.|mba)\s+(?:or|/|and)\s+ph\.?\s?d"
    r"|ph\.?\s?d\.?\s+(?:or|/)\s+(?:master'?s?|ms)"
    r"|graduate\s+students?\s+only"
    r"|only\s+(?:open\s+to\s+)?graduate\s+students"
    r"|(?:currently\s+)?(?:enrolled\s+in|pursuing)\s+(?:a\s+)?(?:ph\.?\s?d|doctoral|"
    r"master'?s?)\s+(?:program|degree)?(?:\s+only)?"
    r"|must\s+(?:have|hold)\s+(?:a\s+)?(?:completed\s+)?(?:bachelor|master|ph\.?\s?d|"
    r"undergraduate\s+degree)"
    r"|(?:have|having)\s+(?:already\s+)?(?:completed|earned|obtained)\s+(?:a\s+|your\s+)?"
    r"(?:bachelor|undergraduate\s+degree|ba/bs|b\.s\.|degree)"
    r"|recent\s+graduates?\s+only"
    r"|post[-\s]?graduate\s+students?\s+only"
    r"|doctoral\s+candidates?\s+only"
    # An MBA programme is graduate study by definition, so "first-year MBA
    # student" is not a first-year undergraduate.
    r"|\bmba\s+(?:student|intern|candidate|program)"
    r"|(?:student|candidate)s?\s+(?:currently\s+)?(?:enrolled\s+in|pursuing)\s+(?:an?\s+)?mba"
    r")", re.I)

_PHD_MENTION = re.compile(r"\b(ph\.?\s?d|doctoral)\b", re.I)
_UNDERGRAD_WORD = re.compile(r"\bundergrad(?:uate)?s?\b", re.I)
# Verbs that mark a degree as already finished rather than in progress.
_COMPLETION = re.compile(
    r"\b(completed|earned|obtained|conferred|graduated|already\s+(?:have|hold)|"
    r"must\s+(?:have|hold)|prior\s+to\s+(?:the\s+)?start)\b", re.I)
_UNDERGRAD_MENTION = re.compile(
    r"\b(undergraduate|undergrad|bachelor'?s?|baccalaureate|b\.s\.|b\.a\.|bs/ba|ba/bs)\b", re.I)

_GRAD_KEYWORD = re.compile(
    r"\b(graduat\w+|class\s+of|degree\s+completion|conferral|commencement)\b", re.I)
_SEASON_YEAR = re.compile(r"\b(spring|summer|fall|autumn|winter)\s+20\d{2}\b", re.I)
_MONTH_YEAR = re.compile(
    r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+(20\d{2})\b", re.I)
_BARE_YEAR = re.compile(r"\b(20[2-4]\d)\b")

_NEW_GRAD = re.compile(
    r"\b(new\s?grad(?:uate)?\s+(?:role|position|program|hire)|full[-\s]?time\s+(?:new\s?grad|"
    r"entry[-\s]?level)|entry[-\s]?level\s+full[-\s]?time)\b", re.I)

# --- restriction badges --------------------------------------------------

_BADGES: list[tuple[str, re.Pattern[str]]] = [
    ("US citizenship", re.compile(
        r"\b(u\.?s\.?\s+citizen(?:s|ship)?|united\s+states\s+citizen(?:s|ship)?|citizens?\s+only)", re.I)),
    ("Security clearance", re.compile(r"\b(security clearance|secret clearance|ts/sci|top secret|able to obtain a clearance|active clearance)", re.I)),
    ("No visa sponsorship", re.compile(r"\b((?:will|can|do)\s?not\s+(?:be\s+able\s+to\s+)?(?:provide|offer|sponsor)[^.]{0,30}sponsor\w*|unable to sponsor|no visa sponsorship|without sponsorship now or in the future)", re.I)),
    ("ITAR / export control", re.compile(r"\b(itar|export control|u\.?s\.? person)", re.I)),
    ("Specific group", re.compile(r"\b(historically black|hbcu|hispanic[-\s]serving|women\s+(?:and|or)\s+non[-\s]binary|underrepresented\s+(?:students|groups|minorit)|first[-\s]generation|members? of the\b)", re.I)),
    ("Specific school", re.compile(r"\b(must be enrolled at|students? (?:at|of) the university of|partner (?:school|university|campus)|target school)", re.I)),
    ("Veteran status", re.compile(r"\b(veterans? only|military veterans?\s+program)", re.I)),
]


@dataclass
class Verdict:
    label: str
    evidence: str = ""
    reason: str = ""
    badges: list[str] = field(default_factory=list)
    standing: str = ""
    signals: dict[str, list[str]] = field(default_factory=dict)

    @property
    def label_text(self) -> str:
        return LABEL_TEXT[self.label]


def _is_soft(sentence: str) -> bool:
    return bool(_SOFT.search(sentence))


def _levels_in(sentence: str) -> set[int]:
    found: set[int] = set()
    low = sentence.lower()
    for word, level in _LEVEL_FROM_WORD.items():
        if re.search(rf"\b{re.escape(word)}s?\b", low):
            found.add(level)
    if re.search(r"\bpenultimate\b", low):
        found.add(3)
    if re.search(r"\bfinal[-\s]?year\b", low):
        found.add(4)
    return found


def _grad_dates_in(sentence: str) -> list[tuple[int, int]]:
    """(year, month) graduation dates or ranges mentioned. Season+year pairs are
    stripped first so 'Summer 2027' is not mistaken for a graduation date."""
    cleaned = _SEASON_YEAR.sub(" ", sentence)
    dates: list[tuple[int, int]] = []
    for m in _MONTH_YEAR.finditer(cleaned):
        dates.append((int(m.group(2)), MONTHS[m.group(1).lower()]))
    if not dates:
        for m in _BARE_YEAR.finditer(cleaned):
            dates.append((int(m.group(1)), 0))
    return dates


def _grad_window_verdict(sentence: str, grad_year: int, grad_month: int):
    """(fits, span): True if the student's graduation fits what the sentence
    allows, False if excluded, None if the sentence says nothing usable. span
    marks the clause that decided it, for the evidence shown on the card."""
    kw = _GRAD_KEYWORD.search(sentence)
    if not kw:
        return None, None
    dates = _grad_dates_in(sentence)
    if not dates:
        return None, None
    span = (kw.start(), kw.end())
    m_last = None
    for m_last in _MONTH_YEAR.finditer(_SEASON_YEAR.sub(" ", sentence)):
        pass
    if m_last:
        span = (kw.start(), m_last.end())
    years = {y for y, _ in dates}
    if len(dates) >= 2 and re.search(r"\b(between|through|to|and|-|–)\b", sentence, re.I):
        lo, hi = min(dates), max(dates)
        lo_key = lo[0] * 12 + (lo[1] or 1)
        hi_key = hi[0] * 12 + (hi[1] or 12)
        me = grad_year * 12 + grad_month
        return (lo_key <= me <= hi_key), span
    if grad_year in years:
        return True, span
    # Only treat it as an exclusion when every year named is in the past relative
    # to the student's graduation; "graduating 2031 or later" should not exclude.
    if all(y < grad_year for y in years):
        return False, span
    return None, span


# Group and school badges need restriction language nearby. "Women and
# non-binary applicants are encouraged to apply" and boilerplate EEO statements
# are invitations, not restrictions, and must not be badged as limits.
_CONDITIONAL_BADGES = {"Specific group", "Specific school", "Veteran status"}

_RESTRICTS = re.compile(
    r"\b(must\s+be|must\s+have|required|require[sd]?|only|limited\s+to|restricted\s+to|"
    r"exclusively|reserved\s+for|eligibility|eligible\s+candidates|open\s+to|"
    r"program\s+is\s+for|is\s+for\s+members|applicants?\s+must)\b", re.I)

_INVITES = re.compile(
    r"\b(encouraged?\s+to\s+apply|we\s+welcome|welcomes?\s+applications|"
    r"equal\s+(?:opportunity|employment)|regardless\s+of|celebrate|does\s+not\s+discriminate|"
    r"all\s+backgrounds|diverse\s+candidates|without\s+regard\s+to|affirmative\s+action)\b",
    re.I)


def find_badges(text: str) -> list[str]:
    """Restriction badges. Shown so the student can check them -- we never judge
    whether they qualify."""
    out: list[str] = []
    sents = sentences(text or "")
    for name, pattern in _BADGES:
        if name not in _CONDITIONAL_BADGES:
            if pattern.search(text or ""):
                out.append(name)
            continue
        for s in sents:
            if pattern.search(s) and _RESTRICTS.search(s) and not _INVITES.search(s):
                out.append(name)
                break
    return out


def classify(
    text: Optional[str],
    term: Optional[Term] = None,
    *,
    graduation_year: int = 2029,
    graduation_month: int = 5,
    enrollment_fall_year: int = 2025,
    title: str = "",
    fetched: bool = True,
) -> Verdict:
    """Label one posting. `text` is the full description."""
    # The title alone can be decisive. An MBA internship requires enrolment in a
    # graduate business programme, so it is settled whether or not the
    # description could be read -- and these otherwise pile up in "Check first".
    m_title = _MBA_TITLE.search(title or "")
    if m_title:
        return Verdict(
            NOT_ELIGIBLE, shorten(title, 160),
            reason="The title says this is an MBA internship, which requires a graduate degree programme.",
            standing=standing_label(term, enrollment_fall_year),
        )

    if not fetched or not text or len(text.strip()) < 40:
        return Verdict(
            CHECK_FIRST,
            reason="No description could be fetched, so class year is unknown.",
            standing=standing_label(term, enrollment_fall_year),
        )

    level = standing_for_term(term, enrollment_fall_year)
    standing_txt = standing_label(term, enrollment_fall_year)
    sents = sentences(text)

    hard_excl: list[str] = []
    hard_incl: list[str] = []
    degree_incl: list[str] = []
    soft_excl: list[str] = []
    fresh: list[str] = []
    # A subset of hard_excl: requirements for a graduate degree. Kept apart
    # because no first-year phrasing may override one.
    grad_excl: list[str] = []

    full_lower = text.lower()
    has_undergrad = bool(_UNDERGRAD_MENTION.search(text))

    for s in sents:
        soft = _is_soft(s)

        # Graduate-degree-only requirements.
        m = _GRAD_ONLY.search(s)
        if m:
            # A sentence that invites undergraduates alongside graduate students
            # is not exclusive ("Undergraduate, Master's or PhD students may
            # apply"), but one that requires a *finished* degree still is
            # ("must have completed an undergraduate degree").
            invites_undergrad = bool(_UNDERGRAD_ENROLLED.search(s) or _UNDERGRAD_WORD.search(s))
            if invites_undergrad and not _COMPLETION.search(s):
                pass
            elif soft:
                soft_excl.append((s, m.span()))
            else:
                hard_excl.append((s, m.span()))
                grad_excl.append((s, m.span()))

        # Explicit openness to any undergraduate.
        m_all = _ALL_UNDERGRAD.search(s) or _NEGATED_RESTRICTION.search(s)
        if m_all:
            hard_incl.append((s, m_all.span()))

        # Enrolled-in-an-undergraduate-degree phrasing.
        m_deg = _UNDERGRAD_ENROLLED.search(s)
        if m_deg:
            degree_incl.append((s, m_deg.span()))

        # Freshman targeting.
        if not re.search(r"\bnot\s+(?:open\s+to|for|eligible)\b", s, re.I):
            m_fs = _FRESHMAN_STRONG.search(s)
            m_fw = _FRESHMAN_WEAK.search(s)
            # A sentence running the whole way to "senior" is an enumeration of
            # every class year, not a first-year programme -- often a dropdown
            # dumped into the text ("Freshman Sophmore Junior Senior N/A"). It
            # still includes us, so it falls through to the inclusion rules
            # below. "Rising freshmen, sophomores and juniors" stops short of
            # senior and stays a programme.
            if m_fs and not _ALL_YEARS_LIST.search(s):
                fresh.append((s, m_fs.span()))
            elif m_fw and not _UPPER_LEVELS.search(s):
                fresh.append((s, m_fw.span()))

        # Class-year requirements.
        req = _CLASS_REQ.search(s) or _STANDING_NOUN.search(s)
        if req:
            levels = _levels_in(s)
            if levels:
                if level is not None and level in levels:
                    (soft_excl if soft else hard_incl).append((s, req.span()))
                elif level is not None:
                    (soft_excl if soft else hard_excl).append((s, req.span()))
                else:
                    soft_excl.append((s, req.span()))

        # Graduation windows.
        gw, gw_span = _grad_window_verdict(s, graduation_year, graduation_month)
        if gw is True:
            (soft_excl if soft else hard_incl).append((s, gw_span))
        elif gw is False:
            (soft_excl if soft else hard_excl).append((s, gw_span))

    # PhD-only where the posting never mentions undergraduates at all.
    if not has_undergrad and _PHD_MENTION.search(text) and re.search(
            r"\b(ph\.?\s?d|doctoral)\b[^.]{0,40}\b(candidate|student|intern|researcher)\b",
            text, re.I):
        if not hard_incl:
            for s in sents:
                m_phd = _PHD_MENTION.search(s)
                if m_phd:
                    hard_excl.append((s, m_phd.span()))
                    break

    if _NEW_GRAD.search(full_lower) and not re.search(r"\bintern(ship)?\b", full_lower):
        hard_excl.append((next((s for s in sents if _NEW_GRAD.search(s)),
                               "full-time new grad role"), None))

    badges = find_badges(text)
    signals = {
        "hard_exclusions": [shorten_around(t, sp) for t, sp in hard_excl[:4]],
        "hard_inclusions": [shorten_around(t, sp) for t, sp in hard_incl[:4]],
        "soft": [shorten_around(t, sp) for t, sp in soft_excl[:4]],
        "freshman": [shorten_around(t, sp) for t, sp in fresh[:4]],
        "undergrad_enrolled": [shorten_around(t, sp) for t, sp in degree_incl[:4]],
    }

    def done(label: str, evidence, reason: str) -> Verdict:
        if isinstance(evidence, tuple):
            text_ev = shorten_around(evidence[0], evidence[1])
        else:
            text_ev = shorten(evidence)
        return Verdict(label, text_ev, reason, badges, standing_txt, signals)

    # A sentence reading "open to first-year students" trips the class-year
    # requirement rule as well as the freshman rule: "first year" is not the
    # standing we would hold next summer. But a posting aimed at first-years is
    # exactly the kind we want surfaced, so where every exclusion comes from a
    # sentence that also names first-years, the freshman reading wins.
    fresh_sentences = {s for s, _ in fresh}
    if fresh and not grad_excl and all(s in fresh_sentences for s, _ in hard_excl):
        return done(FRESHMAN_PROGRAM, fresh[0],
                    "Posting explicitly targets first-year or underclass students.")
    if hard_excl and not hard_incl:
        return done(NOT_ELIGIBLE, hard_excl[0],
                    f"Requires a class year or degree you will not have for {term or 'this term'} "
                    f"(you would be a {standing_txt}).")
    if hard_excl and hard_incl:
        return done(CHECK_FIRST, hard_excl[0],
                    "Posting both invites and restricts class years; read it before applying.")
    if hard_incl:
        return done(OPEN, hard_incl[0],
                    f"Text allows your year (you would be a {standing_txt}).")
    # A class-year preference outranks a bare degree-level invitation.
    if soft_excl:
        return done(CHECK_FIRST, soft_excl[0],
                    "Class year is only a preference here, not a stated requirement.")
    if degree_incl:
        return done(OPEN, degree_incl[0],
                    "Open to any enrolled undergraduate; no class year is required.")
    return done(CHECK_FIRST, "", "Nothing rules you out, but the posting never states a class year.")
