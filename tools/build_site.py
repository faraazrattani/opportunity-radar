"""Copy the generated data next to the static site.

The site is served from site/ alone, so it needs its own copy of the JSON. The
canonical files stay in data/ (committed by the daily run); site/data is a build
artefact and is gitignored. Run this after the pipeline, before serving.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data"
DST = ROOT / "site" / "data"

# not_eligible_log.json is deliberately left out: the site never shows those
# roles, and there is no reason to ship the extra payload to every visitor.
FILES = ("roles.json", "status.json", "companies.json")


def main() -> int:
    DST.mkdir(parents=True, exist_ok=True)
    missing = [f for f in FILES if not (SRC / f).exists()]
    if missing:
        print("missing data files: " + ", ".join(missing), file=sys.stderr)
        return 1
    for name in FILES:
        shutil.copy2(SRC / name, DST / name)
        print(f"{name} -> site/data/{name} ({(DST / name).stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
