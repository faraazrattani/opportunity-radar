"""Open N random main-list roles and check three things honestly:
  1. the Apply link resolves,
  2. the posting still looks open,
  3. the stored eligibility label matches a fresh re-read of the page.

Run: python tools/verify_links.py [n] [--seed N]
Reports misses rather than hiding them.
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radar.config import DATA_DIR, Profile, Settings
from radar.eligibility import classify
from radar.enrich import fetch_description
from radar.http import Client
from radar.terms import parse_term

CLOSED = re.compile(
    r"(no longer accepting applications|this (?:job|position|posting|role) is (?:no longer|closed)"
    r"|position (?:has been )?(?:filled|closed)|applications are closed|"
    r"we are no longer accepting|job not found|posting (?:has )?expired|"
    r"this job has expired|404 not found|page not found)", re.I)


def main() -> int:
    n = 15
    seed = 7
    readable_only = False
    args = sys.argv[1:]
    skip = set()
    for i, a in enumerate(args):
        if i in skip:
            continue
        if a == "--seed" and i + 1 < len(args):
            seed = int(args[i + 1])
            skip.add(i + 1)          # the seed value is not the sample size
        elif a == "--readable":
            readable_only = True
        elif a.isdigit():
            n = int(a)

    roles = json.loads((DATA_DIR / "roles.json").read_text())["roles"]
    if readable_only:
        # Only roles whose label was actually derived from fetched text. This is
        # where a wrong label would do real harm, so it is the meaningful check.
        roles = [r for r in roles if r.get("description_fetched")]
    random.seed(seed)
    picks = random.sample(roles, min(n, len(roles)))

    profile, settings = Profile.load(), Settings.load()
    client = Client(settings)

    link_ok = closed_n = label_ok = label_diff = unverifiable = 0
    rows = []

    for r in picks:
        text, ok, note, resolved = fetch_description(client, r["url"], )
        resp_ok = ok or "too short" in note or "careers index" in note
        link_works = ok or note in ("page too short (likely JS-rendered)",
                                   "redirect landed on a careers index, not a posting")
        is_closed = bool(text and CLOSED.search(text[:4000]))

        if link_works:
            link_ok += 1
        if is_closed:
            closed_n += 1

        verdict = None
        if ok and text:
            verdict = classify(
                text, parse_term(r["term"]),
                graduation_year=profile.graduation_year,
                graduation_month=profile.graduation_month,
                enrollment_fall_year=profile.enrollment_fall_year,
                title=r["title"], fetched=True)
            if verdict.label == r["eligibility"]:
                label_ok += 1
            else:
                label_diff += 1
        else:
            unverifiable += 1

        rows.append({
            "title": r["title"], "company": r["company"], "url": r["url"],
            "stored": r["eligibility"], "fresh": verdict.label if verdict else "-",
            "note": note, "closed": is_closed, "link": link_works,
        })

    print("=" * 100)
    print(f"LINK + LABEL VERIFICATION  --  {len(picks)} random main-list roles (seed {seed})")
    print("=" * 100)
    for i, row in enumerate(rows, 1):
        flag = "OK " if row["link"] and not row["closed"] else "MISS"
        match = "match" if row["stored"] == row["fresh"] else (
            "unverifiable" if row["fresh"] == "-" else "MISMATCH")
        print(f"{i:2}. [{flag}] {row['title'][:54]:54} | {row['company'][:18]:18}")
        print(f"     link: {row['note']:52} closed={row['closed']}")
        print(f"     label stored={row['stored']:16} fresh={row['fresh']:16} -> {match}")
        print(f"     {row['url'][:110]}")
    print("-" * 100)
    print(f"links resolving         {link_ok}/{len(picks)}")
    print(f"confirmed closed        {closed_n}")
    print(f"labels re-confirmed     {label_ok}")
    print(f"label mismatches        {label_diff}")
    print(f"not re-checkable        {unverifiable}  (page is JS-rendered or blocks us)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
