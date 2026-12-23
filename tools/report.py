"""Phase 1 proof: print a mixed sample of real labelled roles.
Run: python tools/report.py [n]
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from radar.config import DATA_DIR

ORDER = ["freshman_program", "open", "check_first"]
HEAD = {"freshman_program": "FRESHMAN PROGRAM", "open": "OPEN TO YOU",
        "check_first": "CHECK FIRST", "not_eligible": "NOT ELIGIBLE"}


def main() -> int:
    want = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    roles = json.loads((DATA_DIR / "roles.json").read_text())["roles"]
    status = json.loads((DATA_DIR / "status.json").read_text())
    rejects = json.loads((DATA_DIR / "not_eligible_log.json").read_text())["roles"]

    by_label: dict[str, list] = {k: [] for k in ORDER}
    for r in roles:
        by_label.setdefault(r["eligibility"], []).append(r)
    for v in by_label.values():
        v.sort(key=lambda r: -r["fit"])

    print("=" * 100)
    print("OPPORTUNITY RADAR  --  PHASE 1 DATA PROOF")
    print("=" * 100)
    c = status["counts"]
    print(f"generated          {status['generated_at']}")
    print(f"collected          {c['collected']}  ->  {c['after_dedupe']} after dedupe "
          f"({c['duplicates_removed']} duplicates collapsed)")
    print(f"on the main list   {c['shown']}")
    print(f"ruled out (logged) {c['not_eligible']}")
    ok = sum(1 for s in status["sources"] if s["ok"])
    print(f"sources            {ok}/{len(status['sources'])} responded")
    print(f"label mix          " + ", ".join(
        f"{HEAD[k]}: {len(by_label.get(k, []))}" for k in ORDER))
    print()

    # Mix: all freshman programs, then fill from open, then check_first.
    picks: list = []
    picks += by_label.get("freshman_program", [])[: max(3, want // 5)]
    picks += by_label.get("open", [])[: want - len(picks) - 5]
    picks += by_label.get("check_first", [])[: want - len(picks)]
    picks = picks[:want]

    for i, r in enumerate(picks, 1):
        print("-" * 100)
        print(f"{i:2}. [{HEAD[r['eligibility']]}]  fit {r['fit']}/100   {r['title']}")
        print(f"    {r['company']}  |  {', '.join(r['locations'][:3]) or 'location not stated'}"
              f"  |  {r['term']}{'  |  REMOTE' if r['remote'] else ''}")
        if r.get("pay"):
            print(f"    pay: {r['pay']}")
        print(f"    you would be: {r['standing'] or 'unknown'}")
        print(f"    why this label: {r['eligibility_reason']}")
        if r.get("eligibility_evidence"):
            print(f"    supporting phrase: \"{r['eligibility_evidence']}\"")
        else:
            print(f"    supporting phrase: (none -- posting states no class year)")
        if r.get("badges"):
            print(f"    badges: {', '.join(r['badges'])}")
        print(f"    when to apply: {_when(r)}")
        print(f"    apply: {r['url']}")
    print("-" * 100)

    print("\nSAMPLE OF WHAT WAS RULED OUT (kept in data/not_eligible_log.json):")
    for r in rejects[:6]:
        print(f"  - {r['title'][:52]:52} | {r['company'][:20]:20} | {r['term']}")
        print(f"      \"{(r['evidence'] or '')[:150]}\"")

    failed = status["failed_sources"]
    print(f"\nSOURCES THAT FAILED THIS RUN: {len(failed)}")
    for name in failed[:12]:
        err = next((s["error"] for s in status["sources"] if s["name"] == name), "")
        print(f"  - {name}: {err}")
    return 0


def _when(r: dict) -> str:
    if r.get("deadline"):
        return f"deadline stated: {r['deadline']}"
    if r.get("date_posted"):
        from datetime import date
        try:
            days = (date.today() - date.fromisoformat(r["date_posted"])).days
            return f"no deadline listed, posted {days} days ago, apply soon"
        except ValueError:
            pass
    return "no deadline listed, apply soon"


if __name__ == "__main__":
    raise SystemExit(main())
