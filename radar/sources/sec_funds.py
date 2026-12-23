"""Small investment advisers from the SEC's public Form ADV bulk data.

These are the "small funds to contact" -- firms that rarely post internships, so
the way in is a short, specific email rather than an application form.

Two rules govern this module:

  * The SEC asks automated clients to identify themselves with a real contact
    address. Without one configured this module does not make a single request;
    it reports itself as off rather than sending a made-up address.
  * Form ADV does not record strategy. It records client types, assets and head
    count. So a firm's strategy is marked unconfirmed unless its own website
    says otherwise, and the card says which it is.
"""
from __future__ import annotations

import gzip
import io
import os
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any, Iterator, Optional

from ..config import CONFIG_DIR, Settings
from ..http import Client
from ..models import Company, SourceResult

BASE = "https://reports.adviserinfo.sec.gov/reports/CompilationReports"
# The SEC posts a dated file each month; the exact date moves, so recent
# candidates are tried in turn and the first that exists is used.
FEEDS = ("IA_FIRM_SEC_Feed_{d}.xml.gz", "IA_ERA_FIRM_SEC_Feed_{d}.xml.gz")

# Firms whose business is retail financial planning, not managing a fund.
_PLANNING = re.compile(
    r"\b(financial\s+planning|\bwealth\b|retirement\s+plan|financial\s+advisors?|"
    r"insurance|tax\s+service|estate\s+planning|family\s+wealth|private\s+client\s+group|"
    r"financial\s+group|benefit\s+consult)", re.I)

# Names that suggest an investment manager rather than a planner.
_INVESTOR = re.compile(
    r"\b(capital|partners|asset\s+management|investment\s+management|advisors?|"
    r"management\s+(?:co|company|llc|lp)|fund|global\s+macro|opportunit\w+|"
    r"research|value|equity|alpha|quantitative|systematic|trading)\b", re.I)

_QUANT = re.compile(r"\b(quant\w*|systematic|statistical|algorithmic)\b", re.I)
_EQUITY = re.compile(r"\b(equity|value|long[-\s]?short|fundamental|opportunit\w+)\b", re.I)


def contact_email() -> str:
    """The address the SEC User-Agent identifies us by, or "" if unset.

    Read from the SEC_CONTACT_EMAIL environment variable (a GitHub Secret in
    the daily run) or config/private.yaml, which is gitignored. It is never
    committed and never shown on the site.
    """
    env = (os.environ.get("SEC_CONTACT_EMAIL") or "").strip()
    if env:
        return env
    path = CONFIG_DIR / "private.yaml"
    if path.exists():
        import yaml
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:
            return ""
        return str(raw.get("sec_contact_email") or "").strip()
    return ""


def _candidate_urls(today: Optional[date] = None, back_days: int = 75) -> Iterator[str]:
    day = today or date.today()
    for delta in range(0, back_days):
        d = day - timedelta(days=delta)
        stamp = d.strftime("%m_%d_%Y")
        for name in FEEDS:
            yield f"{BASE}/{name.format(d=stamp)}"


def _attr(elem: Optional[ET.Element], *names: str) -> str:
    if elem is None:
        return ""
    for n in names:
        v = elem.get(n)
        if v:
            return str(v).strip()
    return ""


def _number(raw: str) -> int:
    digits = re.sub(r"[^0-9]", "", raw or "")
    return int(digits) if digits else 0


def _firm_to_company(firm: ET.Element, settings: Settings, today: str) -> Optional[Company]:
    info = firm.find("Info")
    name = _attr(info, "BusNm", "LegalNm")
    if not name:
        return None

    # Item 7.B asks whether the adviser advises any private fund. That single
    # answer separates a fund manager from a retail financial planner far more
    # reliably than the firm's name does, and it is the reason this source is
    # worth reading at all.
    if _attr(firm.find(".//Item7B"), "Q7B").upper() != "Y":
        return None
    if _PLANNING.search(name):
        return None

    addr = firm.find("MainAddr")
    if _attr(addr, "Cntry") not in ("United States", ""):
        return None
    city = _attr(addr, "City").title()
    state = _attr(addr, "State")
    where = ", ".join(x for x in (city, state) if x)
    if not where:
        return None

    # Every Item node sits under FormInfo/Part1A, not directly under Firm.
    employees = _number(_attr(firm.find(".//Item5A"), "TtlEmp"))
    max_emp = int((settings.sec or {}).get("max_employees", 50))
    if employees and employees > max_emp:
        return None

    aum_raw = _number(_attr(firm.find(".//Item5F"), "Q5F2C", "Q5F2A"))
    min_aum = int((settings.sec or {}).get("min_aum_musd", 25)) * 1_000_000
    if aum_raw and aum_raw < min_aum:
        return None

    # Many filers give a LinkedIn page here. That is not the firm's own site,
    # and LinkedIn must never be requested, so it is not recorded as one.
    website = ""
    for node in firm.iter("WebAddr"):
        raw = (node.text or "").strip()
        if not raw.startswith(("http://", "https://", "www.")):
            continue
        candidate = raw if raw.startswith("http") else "https://" + raw
        if Client.is_blocked(candidate) or re.search(
                r"(facebook|twitter|x\.com|instagram|youtube|crunchbase)\.", candidate, re.I):
            continue
        website = candidate
        break

    # Exempt reporting advisers file an abbreviated form with no head count and
    # no assets. That absence is itself informative: a firm only qualifies as
    # exempt if it is small, so say that rather than showing empty fields.
    era = _attr(firm.find("Rgstn"), "FirmType").upper() == "ERA"
    if not era and not aum_raw and not employees:
        return None

    # Form ADV records who they advise and how much, never how they invest. The
    # name is the only hint, and a hint is not a fact.
    if _QUANT.search(name):
        what = "Advises private funds. Name suggests a quantitative or systematic manager."
    elif _EQUITY.search(name):
        what = "Advises private funds. Name suggests a fundamental or value equity manager."
    else:
        what = "Advises private funds. Form ADV does not record the strategy."

    if era:
        why = ("Exempt reporting adviser, so small by definition \u2014 a direct email "
               "can reach someone who decides.")
    elif employees and employees <= 20:
        why = f"{employees} people, so a direct email reaches a decision maker."
    else:
        why = "Under 50 staff and managing outside money."

    return Company(
        name=name.title() if name.isupper() else name,
        kind="fund",
        website=website,
        city=where,
        what=what,
        team_size=employees,
        stage="Strategy unconfirmed",
        aum=f"${aum_raw/1_000_000:,.0f}M" if aum_raw else "",
        strategy_confirmed=False,
        source="sec_adv",
        date_first_seen=today,
        why_fit=why,
    )


def collect(client: Client, settings: Settings, limit: int = 400) -> list[SourceResult]:
    name = "sec_adv"
    if not (settings.sec or {}).get("enabled", True):
        return [SourceResult(name, ok=True, error="disabled in settings")]

    email = contact_email()
    if not email:
        # Not an error: a deliberate stop. The SEC asks for real contact
        # details and we will not invent them.
        return [SourceResult(
            name, ok=False,
            error="no SEC_CONTACT_EMAIL set, so no request was made to sec.gov")]

    today = date.today().isoformat()
    headers = {"User-Agent": f"OpportunityRadar/1.0 ({email})",
               "Accept-Encoding": "gzip, deflate"}

    blob = b""
    used = ""
    for url in _candidate_urls():
        resp = client.fetch(url, headers=headers, binary=True)
        if resp.ok and resp.content and len(resp.content) > 10_000:
            blob = resp.content
            used = url
            break
    if not blob:
        return [SourceResult(name, ok=False,
                             error="no Form ADV compilation file found in the last 75 days")]

    try:
        raw = gzip.decompress(blob)
    except OSError:
        raw = blob

    out: list[Company] = []
    seen: set[str] = set()
    try:
        for _, firm in ET.iterparse(io.BytesIO(raw), events=("end",)):
            if not firm.tag.endswith("Firm"):
                continue
            company = _firm_to_company(firm, settings, today)
            firm.clear()
            if company and company.name.lower() not in seen:
                seen.add(company.name.lower())
                out.append(company)
    except ET.ParseError as exc:
        return [SourceResult(name, ok=False, error=f"Form ADV XML did not parse: {exc}")]

    # A firm you can look up and write to is worth more than one you cannot, so
    # rank by that before the cap rather than taking whatever came first in the
    # file (which is effectively alphabetical by registration).
    near = re.compile(r"\b(VA|DC|MD|NY|NJ|CT|MA|PA)$", re.I)
    out.sort(key=lambda c: (0 if c.website else 1,
                            0 if near.search(c.city) else 1,
                            c.team_size or 999,
                            c.name.lower()))
    total = len(out)
    out = out[:limit]
    res = SourceResult(name, ok=True, raw_count=total)
    res.companies = out
    res.error = f"from {used.rsplit('/', 1)[-1]}"
    return [res]
