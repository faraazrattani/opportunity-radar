"""Directory rules: contact addresses, routing and the SEC's stop condition."""
import re

from radar.sources.startups import _GENERIC_MAILBOX, _ROBOTICS_CORE
from radar.sources import sec_funds
from radar.config import Settings
from radar.models import Company


def mailbox_ok(addr: str) -> bool:
    return bool(_GENERIC_MAILBOX.fullmatch(addr.split("@")[0]))


def test_only_role_based_addresses_are_collected():
    for good in ("careers@acme.com", "info@acme.com", "hello@acme.io", "jobs@acme.com"):
        assert mailbox_ok(good), good
    # An individual's address is never collected, even when published.
    for personal in ("sarah@acme.com", "j.chen@acme.com", "mike.ross@acme.io"):
        assert not mailbox_ok(personal), personal


def test_marketing_metaphor_is_not_a_robotics_signal():
    assert not _ROBOTICS_CORE.search("PostHog makes your product self-driving")
    assert _ROBOTICS_CORE.search("We build self-driving vehicles")
    assert _ROBOTICS_CORE.search("Hiring a Robotics Engineer")


def test_sec_makes_no_request_without_a_contact_address(monkeypatch):
    """The SEC asks automated clients to identify themselves. With no address
    configured the module must stop, not invent one."""
    monkeypatch.setattr(sec_funds, "contact_email", lambda: "")

    class Boom:
        def fetch(self, *a, **k):
            raise AssertionError("sec.gov must not be contacted without an address")

    results = sec_funds.collect(Boom(), Settings.load())
    assert results[0].ok is False
    assert "SEC_CONTACT_EMAIL" in results[0].error


def test_company_id_is_stable_across_name_formatting():
    a = Company(name="Gecko Robotics, Inc.", kind="startup")
    b = Company(name="Gecko Robotics Inc", kind="startup")
    assert a.id == b.id


def test_forbidden_hosts_are_never_requested():
    """LinkedIn, Indeed and Handshake must not be fetched by any module. The
    block sits in the HTTP client, so a link found in someone else's data
    cannot lead there either."""
    from radar.http import Client
    for url in ("https://www.linkedin.com/company/acme",
                "https://linkedin.com/jobs/view/1",
                "https://uk.indeed.com/viewjob?jk=1",
                "https://app.joinhandshake.com/stu/postings",
                "https://lnkd.in/abc"):
        assert Client.is_blocked(url), url
    for url in ("https://www.1maincapital.com/", "https://boards.greenhouse.io/x",
                "https://notlinkedin.com/x"):
        assert not Client.is_blocked(url), url


def test_blocked_host_fetch_returns_an_error_not_a_page():
    from radar.http import Client
    from radar.config import Settings
    c = Client(Settings.load())
    resp = c.fetch("https://www.linkedin.com/company/acme")
    assert resp.ok is False and "never-request" in resp.error


def test_wealth_managers_are_excluded_from_the_fund_list():
    from radar.sources.sec_funds import _PLANNING
    for planner in ("Arena Private Wealth", "Astra Wealth Partners",
                    "Beverly Hills Private Wealth, Llc", "Smith Financial Planning"):
        assert _PLANNING.search(planner), planner
    for fund in ("1 Main Capital Management, Llc", "11 Capital Partners Lp",
                 "Tiger Global Management", "Smith Family Office"):
        assert not _PLANNING.search(fund), fund


def test_malformed_blocked_host_without_a_tld_is_still_blocked():
    """SEC filings contain "https://www.linkedin/company/x" with no .com. Host
    labels are matched individually so that still blocks."""
    from radar.http import Client
    assert Client.is_blocked("https://www.linkedin/company/catholic-investment")
    assert Client.is_blocked("https://indeed/jobs")
    assert not Client.is_blocked("https://linkedinclone.io/x")


def test_a_role_is_only_closed_when_the_page_confirms_it():
    """A timeout or a block is not proof that a job closed."""
    from radar.recheck import check_one
    from radar.http import Response

    class Fake:
        def __init__(self, resp): self.resp = resp
        def fetch(self, *a, **k): return self.resp
        @staticmethod
        def is_blocked(url): return False

    gone = Fake(Response(False, 404, "", "u", error="HTTP 404"))
    assert check_one(gone, {"url": "https://x.com/j"})[0] is True

    said_so = Fake(Response(True, 200, "<p>This position has been filled.</p>", "u"))
    assert check_one(said_so, {"url": "https://x.com/j"})[0] is True

    # None of these prove anything.
    for resp in (Response(False, 0, "", "u", error="ConnectTimeout"),
                 Response(False, 403, "", "u", error="HTTP 403"),
                 Response(False, 429, "", "u", error="HTTP 429"),
                 Response(True, 200, "<p>Apply now for this role.</p>", "u")):
        closed, note = check_one(Fake(resp), {"url": "https://x.com/j"})
        assert closed is False, (resp.status, note)
