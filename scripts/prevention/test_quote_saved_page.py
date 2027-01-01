#!/usr/bin/env python3
"""C4 quote must be checked against the 31 December saved page, not the 15 December copy of the same URL."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from prevention import check_quote_on_page as cqp

C4 = ROOT / "sources" / "C4-SCORED-20261231.md"
EV = ROOT / "sources" / "EV-W2-DEC15-SCORED-20261215.md"
SAVED = ROOT / "local" / "prepared" / "SCORE-C4" / "saved-page-text.txt"
STALE = ROOT / "archive" / "2026-12-15" / "www-eics-scei-gc-ca-report-rapport-imports-of-electric-vehicles-from-china-htm-0336" / "page.txt"
FIGURE = "EVs-China 49,000 20,868 28,132"

def main() -> int:
    c4 = C4.read_text(encoding="utf-8")
    saved = SAVED.read_text(encoding="utf-8", errors="replace")
    stale = STALE.read_text(encoding="utf-8", errors="replace")
    checks = []
    checks.append(("C4 quotes the 31 December utilized figure", FIGURE in c4))
    checks.append(("31 December saved text holds that figure", FIGURE in saved))
    checks.append(("15 December copy does not hold that figure", FIGURE not in stale))
    checks.append(("C4 names its 31 December saved text", str(SAVED) in c4))
    checks.append(("C4 passes against its saved text", cqp.check_record(C4) == []))
    checks.append(("EV-W2-DEC15 still passes on its 15 December copy", cqp.check_record(EV) == []))
    checks.append(("figure is absent from the stale shared copy", not cqp.quote_in_text(FIGURE, stale)))
    bad = 0
    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
        if not ok:
            bad += 1
    print("QUOTE SAVED PAGE TEST:", "PASS" if bad == 0 else "FAIL")
    return 1 if bad else 0

if __name__ == "__main__":
    raise SystemExit(main())
