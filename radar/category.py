"""Route a role to one or more site tabs."""
from __future__ import annotations

import re

SOFTWARE = "software"
ROBOTICS = "robotics"
FUNDS = "funds"

_ROBOTICS = re.compile(
    r"\b(robot\w*|mechatronic\w*|embedded|firmware|controls?\s+engineer|control\s+systems?|"
    r"hardware|mechanical|electrical|electronics|pcb|cad|solidworks|fusion\s?360|"
    r"motor|actuator|servo|kinematic\w*|manufactur\w+|automation|autonom\w+|"
    r"avionics|aerospace|propulsion|gnc|guidance|sensor|lidar|perception|slam|"
    r"fpga|verilog|vhdl|rtl|asic|analog|power\s+electronics|thermal|fluid|"
    r"structural|additive|machining|cnc|test\s+engineer|systems\s+engineer)", re.I)

_QUANT = re.compile(
    r"\b(quant\w*|trading|trader|portfolio|equity\s+research|investment|research\s+analyst|"
    r"asset\s+management|hedge\s+fund|systematic|alpha|market\s+making|execution|"
    r"risk\s+management|derivatives|fixed\s+income|macro)", re.I)

# Deliberately no bare "engineer" or "systems": they carry no software meaning on
# their own, and they dragged 201 hardware roles -- Thermal Engineer Intern,
# Optics-Physics Sensor Engineering Co-op -- into the Software / CS tab.
_SOFTWARE = re.compile(
    r"\b(software|swe|developer|backend|back[-\s]end|frontend|front[-\s]end|"
    r"full[-\s]?stack|machine\s+learning|ml|ai|deep\s+learning|data\s+(?:science|scientist|"
    r"engineer|analyst)|analytics|infrastructure|platform|devops|site\s+reliability|"
    r"security|mobile|ios|android|web|cloud|distributed|compiler|"
    r"nlp|natural\s+language|computer\s+vision|llm|large\s+language|generative|"
    r"reinforcement\s+learning|neural|algorithm|quantum\s+computing|simulation)", re.I)


def tabs_for(title: str, description: str, company_category: str = "") -> list[str]:
    """Which tabs a role belongs in. A quant or software role at a fund shows in
    the funds tab as well as its own."""
    blob = f"{title} {description[:2500]}"
    out: list[str] = []

    at_fund = (company_category or "").lower() == "fund"
    if at_fund or _QUANT.search(title):
        out.append(FUNDS)

    if _ROBOTICS.search(title):
        out.append(ROBOTICS)
    elif _ROBOTICS.search(blob) and not _SOFTWARE.search(title):
        out.append(ROBOTICS)

    if _SOFTWARE.search(title) or (company_category or "").lower() == "software":
        if SOFTWARE not in out:
            out.append(SOFTWARE)

    if out:
        return out

    # Title carries no signal. Fall back to the company's own category when we
    # know it, then to a clearly technical description. Otherwise the role is
    # dropped rather than padding a tab it does not belong in.
    cat = (company_category or "").lower()
    if cat == "robotics":
        return [ROBOTICS]
    if cat == "software":
        return [SOFTWARE]
    if cat == "fund":
        return [FUNDS]
    if len(set(m.group(0).lower() for m in _SOFTWARE.finditer(description[:2500]))) >= 2:
        return [SOFTWARE]
    if len(set(m.group(0).lower() for m in _ROBOTICS.finditer(description[:2500]))) >= 2:
        return [ROBOTICS]
    return []


OTHER = "other"


def primary_category(tabs: list[str]) -> str:
    for preferred in (ROBOTICS, FUNDS, SOFTWARE):
        if preferred in tabs:
            return preferred
    return OTHER
