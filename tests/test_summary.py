"""Card summaries: never markup, never an API envelope, never boilerplate-first."""
from radar.models import Role
from radar.pipeline import _plain_summary


def mk(text: str, fetched: bool = True) -> Role:
    role = Role(title="t", company="c", url="u", source="s")
    role.description_text = text
    role.description_fetched = fetched
    return role


def test_api_envelope_is_not_a_summary():
    assert _plain_summary(mk('{"widget":"redirect","url":"/x","externalSpa":true}')) == ""


def test_unfetched_description_yields_nothing():
    assert _plain_summary(mk("A perfectly readable sentence about the internship work.",
                             fetched=False)) == ""


def test_role_sentence_beats_company_boilerplate():
    text = ("SpaceX was founded under the belief that a future where humanity is out "
            "exploring the stars is more exciting than one where we are not.\n"
            "As an intern you will work alongside the chip design team on verification "
            "and bring-up of the custom silicon used across our vehicles.")
    assert _plain_summary(text and mk(text)).startswith("As an intern you will work")


def test_falls_back_to_first_real_sentence():
    text = "Acme builds industrial robots for warehouses across North America and Europe."
    assert _plain_summary(mk(text)) == text


def test_markup_never_survives_into_a_summary():
    text = "<p>Join us as an intern and you will work on our robots every single day.</p>"
    assert "<" not in _plain_summary(mk(text))
