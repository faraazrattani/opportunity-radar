"""Eligibility rule tests. Run: python -m pytest tests -q"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radar.eligibility import (CHECK_FIRST, FRESHMAN_PROGRAM, NOT_ELIGIBLE, OPEN,
                               find_badges)
from radar.eligibility import classify as _classify
from radar.terms import parse_term, standing_label

S27 = parse_term("Summer 2027")
S28 = parse_term("Summer 2028")


def classify(text, term=None, **kw):
    """Every test here describes one student: enrolled autumn 2026, graduating
    May 2030, so a rising sophomore for Summer 2027 and a rising junior for
    Summer 2028. Stated here rather than inherited from a library default, so
    the tests keep testing the same person whatever the defaults become."""
    kw.setdefault("graduation_year", 2030)
    kw.setdefault("graduation_month", 5)
    kw.setdefault("enrollment_fall_year", 2026)
    return _classify(text, term, **kw)
F27 = parse_term("Fall 2027")

PAD = ("We are hiring an intern to work with our engineering team on real projects. "
       "You will write code, review designs and present your results. ")


def label(text, term=S27, **kw):
    return classify(PAD + text, term, **kw).label


# --- the five named cases ------------------------------------------------

def test_rising_juniors_excluded_for_summer_2027():
    v = classify(PAD + "Applicants must be rising juniors at the time of the internship.", S27)
    assert v.label == NOT_ELIGIBLE
    assert "rising junior" in v.evidence.lower()


def test_rising_juniors_allowed_for_summer_2028():
    """Same sentence, later term: the student IS a rising junior in summer 2028."""
    v = classify(PAD + "Applicants must be rising juniors at the time of the internship.", S28)
    assert v.label == OPEN


def test_graduating_between_december_2027_and_june_2028():
    v = classify(PAD + "Candidates must be graduating between December 2027 and June 2028.", S27)
    assert v.label == NOT_ELIGIBLE
    assert "december 2027" in v.evidence.lower()


def test_all_undergraduates_welcome():
    v = classify(PAD + "All undergraduate students are welcome to apply, regardless of class year.", S27)
    assert v.label == OPEN


def test_phd_only():
    v = classify(PAD + "This research internship is open to PhD students only.", S27)
    assert v.label == NOT_ELIGIBLE


def test_no_class_year_mentioned():
    v = classify(PAD + "You will build embedded firmware for our motor controllers.", S27)
    assert v.label == CHECK_FIRST
    assert v.evidence == ""


# --- preferred vs required ----------------------------------------------

def test_preferred_junior_standing_is_check_first():
    v = classify(PAD + "Junior standing is preferred but not required.", S27)
    assert v.label == CHECK_FIRST


def test_ideally_rising_senior_is_check_first():
    assert label("Ideally you are a rising senior in a relevant field.") == CHECK_FIRST


def test_required_junior_standing_excluded():
    assert label("Candidates must have junior standing by June 2027.") == NOT_ELIGIBLE


# --- freshman programs ---------------------------------------------------

def test_freshman_program():
    v = classify(PAD + "This program is designed for first-year students exploring engineering.", S27)
    assert v.label == FRESHMAN_PROGRAM


def test_freshmen_and_sophomores():
    assert label("We welcome freshmen and sophomores to apply.") == FRESHMAN_PROGRAM


def test_rising_sophomore_program():
    assert label("Open to rising sophomores interested in quantitative research.") == FRESHMAN_PROGRAM


def test_not_open_to_first_years_is_not_a_freshman_program():
    assert label("This role is not open to first-year students; juniors only.") == NOT_ELIGIBLE


# --- degree completion ---------------------------------------------------

def test_completed_bachelors_required():
    assert label("You must have completed a bachelor's degree before starting.") == NOT_ELIGIBLE


def test_masters_or_phd():
    assert label("Open to Master's or PhD candidates in robotics.") == NOT_ELIGIBLE


def test_phd_alongside_undergrad_is_not_exclusive():
    v = classify(PAD + "Undergraduate, Master's or PhD students may apply.", S27)
    assert v.label != NOT_ELIGIBLE


# --- graduation windows --------------------------------------------------

def test_graduation_year_matches():
    assert label("Must be graduating in 2030.") == OPEN


def test_class_of_2027_excluded():
    assert label("We are recruiting the class of 2027 for this internship.") == NOT_ELIGIBLE


def test_future_graduation_not_excluded():
    """Graduating 2031 or later must not read as an exclusion of 2030."""
    assert label("Open to students graduating in 2031 and beyond.") != NOT_ELIGIBLE


def test_penultimate_year():
    assert label("Applicants must be in their penultimate year of study.") == NOT_ELIGIBLE


# --- fetch failures ------------------------------------------------------

def test_unfetched_description_is_check_first():
    v = classify(None, S27, fetched=False)
    assert v.label == CHECK_FIRST


def test_empty_description_is_check_first():
    assert classify("", S27).label == CHECK_FIRST


def test_short_description_is_check_first():
    assert classify("Intern wanted.", S27).label == CHECK_FIRST


def test_never_guesses_open_without_evidence():
    for text in ["", None, "   ", "Apply now."]:
        assert classify(text, S27).label != OPEN


# --- contradictions ------------------------------------------------------

def test_contradictory_signals_go_to_check_first():
    v = classify(PAD + "All undergraduates may apply. Candidates must be rising seniors.", S27)
    assert v.label == CHECK_FIRST


# --- badges --------------------------------------------------------------

def test_badges():
    assert "US citizenship" in find_badges("Must be a U.S. citizen.")
    assert "Security clearance" in find_badges("Requires an active TS/SCI clearance.")
    assert "No visa sponsorship" in find_badges("We are unable to sponsor visas.")
    assert find_badges("You will write Python.") == []


# --- standing labels -----------------------------------------------------

def test_standing_labels():
    assert standing_label(S27, 2026) == "rising sophomore"
    assert standing_label(S28, 2026) == "rising junior"
    assert standing_label(F27, 2026) == "sophomore"


# --- undergraduate degree enrolment -------------------------------------

def test_pursuing_a_bachelors_is_open():
    v = classify(PAD + "You are currently pursuing a Bachelor's degree in engineering.", S27)
    assert v.label == OPEN
    assert "bachelor" in v.evidence.lower()


def test_enrolled_undergraduate_is_open():
    assert label("Candidates must be an enrolled undergraduate at an accredited university.") == OPEN


def test_bachelors_or_phd_together_is_not_excluded():
    assert label("Pursuing a Bachelor's, Master's or PhD in computer science.") == OPEN


def test_degree_enrolment_does_not_override_class_year_requirement():
    """'Pursuing a bachelor's' must not rescue a hard rising-junior requirement."""
    v = classify(PAD + "You are pursuing a Bachelor's degree. Applicants must be rising juniors.", S27)
    assert v.label == NOT_ELIGIBLE


def test_degree_enrolment_with_preferred_junior_is_check_first():
    v = classify(PAD + "Pursuing a Bachelor's degree. Junior standing preferred.", S27)
    assert v.label == CHECK_FIRST


def test_masters_only_still_excluded():
    assert label("Must be currently enrolled in a Master's degree program.") == NOT_ELIGIBLE


# --- link quality guards -------------------------------------------------

def test_looks_job_specific():
    from radar.enrich import looks_job_specific
    good = [
        "https://job-boards.greenhouse.io/transmarketgroup/jobs/5151569007",
        "https://jobs.lever.co/palantir/09846827-b931-4a9f-bd64-c3bb8860187b",
        "https://jobs.ashbyhq.com/ctgt/f657c2f5-125e-42b6-a68a-646bbea3d155",
        "https://careers.withwaymo.com/jobs/software-engineering-intern-2027",
    ]
    bad = [
        "https://www.rippling.com/careers/open-roles",
        "https://example.com/careers",
        "https://example.com/jobs/",
        "https://boards.example.com/openings",
    ]
    for u in good:
        assert looks_job_specific(u), u
    for u in bad:
        assert not looks_job_specific(u), u


# --- freshman false positives -------------------------------------------

def test_refreshments_is_not_a_freshman_program():
    """'refreshments' contains the letters of 'freshmen'; it must not match."""
    v = classify(PAD + "On-site cafeteria and free refreshments available.", S27)
    assert v.label != FRESHMAN_PROGRAM
    v2 = classify(PAD + "Complimentary snacks & refreshments available on-site.", S27)
    assert v2.label != FRESHMAN_PROGRAM


def test_rising_sophomore_junior_or_senior_is_open_not_freshman_program():
    """A list of every class year is an inclusion, not a first-year programme."""
    v = classify(PAD + "Enrollment in an accredited bachelor's degree program as a "
                       "rising Sophomore, Junior, or Senior.", S27)
    assert v.label == OPEN


def test_rising_freshmen_sophomores_and_juniors_is_a_freshman_program():
    """Naming freshmen explicitly still counts, even alongside juniors."""
    v = classify(PAD + "We're offering a unique opportunity for rising college freshman, "
                       "sophomores, and juniors to learn in a fast-paced startup.", S27)
    assert v.label == FRESHMAN_PROGRAM


def test_rising_sophomore_alone_is_a_freshman_program():
    assert label("Open to rising sophomores interested in quantitative research.") == FRESHMAN_PROGRAM


# --- badge false positives ----------------------------------------------

def test_eeo_boilerplate_is_not_a_restriction_badge():
    assert find_badges("We are an equal opportunity employer and members of the "
                       "community are encouraged to apply.") == []
    assert find_badges("Women and non-binary applicants are encouraged to apply.") == []
    assert find_badges("We celebrate first-generation college students.") == []


def test_real_group_restrictions_are_badged():
    assert "Specific group" in find_badges(
        "This program is for members of the National Society of Black Engineers.")
    assert "Specific group" in find_badges("Must be a member of the sponsoring organization.")


def test_citizenship_badge_is_unconditional():
    assert "US citizenship" in find_badges(
        "Applicants must be U.S. citizens. We are an equal opportunity employer.")


# --- term parsing --------------------------------------------------------

def test_year_before_season_is_parsed():
    """Employers often write '2027 Summer Intern' rather than 'Summer 2027'."""
    from radar.terms import parse_term
    assert str(parse_term("2027 Summer Intern, BS/MS, Software Engineer")) == "Summer 2027"
    assert str(parse_term("2028 Fall Co-op")) == "Fall 2028"
    assert str(parse_term("Summer 2027 Intern")) == "Summer 2027"


def test_title_term_beats_description_term():
    from radar.terms import term_from_title
    assert str(term_from_title("2027 Summer People Operations Intern")) == "Summer 2027"


def test_class_year_dropdown_dump_is_not_a_freshman_program():
    """A form field listing every year is an enumeration, not a programme."""
    v = classify("No answer -- Freshman Sophmore Junior Senior N/A",
                 parse_term("Summer 2027"), graduation_year=2030, graduation_month=5,
                 enrollment_fall_year=2026, title="Business Analytics Intern", fetched=True)
    assert v.label != "freshman_program"


def test_freshman_through_junior_is_still_a_freshman_program():
    v = classify("We're offering a unique opportunity for rising college freshman, "
                 "sophomores, and juniors to learn in a fast-paced startup environment.",
                 parse_term("Summer 2027"), graduation_year=2030, graduation_month=5,
                 enrollment_fall_year=2026, title="Mechanical Engineer Intern", fetched=True)
    assert v.label == "freshman_program"


def test_first_year_only_posting_is_a_freshman_program_not_an_exclusion():
    """"First-year students" is a class year we do not hold next summer, but a
    posting aimed at first-years is precisely what we want at the top."""
    for text in ("Open to first-year students from any major.",
                 "Open to first-year students from any undergraduate major.",
                 "This insight programme is for first year undergraduate students."):
        v = classify(text, parse_term("Summer 2027"), graduation_year=2030,
                     graduation_month=5, enrollment_fall_year=2026,
                     title="Intern", fetched=True)
        assert v.label == "freshman_program", (text, v.label, v.reason)


def test_mba_internship_is_not_eligible():
    v = classify("The MBA Internship is a 10-12 week summer program for full-time "
                 "first-year MBA students at a top business school.",
                 parse_term("Summer 2027"), graduation_year=2030, graduation_month=5,
                 enrollment_fall_year=2026, title="MBA Intern", fetched=True)
    assert v.label == "not_eligible"


def test_mba_in_the_title_is_decisive_even_without_a_description():
    v = classify("", parse_term("Summer 2027"), graduation_year=2030, graduation_month=5,
                 enrollment_fall_year=2026, title="Go-to-Market MBA Intern (Summer 2027)",
                 fetched=False)
    assert v.label == "not_eligible"


def test_first_year_phrasing_cannot_rescue_a_graduate_requirement():
    v = classify("The MBA Internship is a 10-12 week program for first-year MBA students "
                 "currently pursuing a master's degree.",
                 parse_term("Summer 2027"), graduation_year=2030, graduation_month=5,
                 enrollment_fall_year=2026, title="Operations Intern", fetched=True)
    assert v.label == "not_eligible"
