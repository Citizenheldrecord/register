#!/usr/bin/env python3
"""Score by section on scored.html, computed from data/entries.csv only
(Barry go t5731u, 23 December 2026). Display only: never writes entries.csv.

Uses the same promise states as the front page (tools/check_public_page_counts.py
count_states) and groups each promise by its section cell in data/entries.csv
(CANADA, WATCH, DESK, RECORDED). The block sits between the markers
<!-- SCORE-BY-SECTION --> and <!-- /SCORE-BY-SECTION -->, just before the
"Every result since the register began" line. Idempotent.

  python3 scripts/score_by_section.py [--root DIR] [--today YYYY-MM-DD] [--write]
"""
from __future__ import annotations

import argparse, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

START, END = "<!-- SCORE-BY-SECTION -->", "<!-- /SCORE-BY-SECTION -->"
SECTIONS = [
    ("CANADA", "Canada"),
    ("WATCH", "Outside files we watch"),
    ("DESK", "The register's own tests"),
    ("RECORDED", "Recorded baselines"),
]
COLS = [("PASS", "Passed"), ("FAILED", "Failed"), ("Recorded", "Recorded as fact"),
        ("Open", "Open"), ("Due", "Past their date, not yet scored")]
OTHER = ["Replaced", "Proposed", "Repeating"]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def table(rows, today):
    c = counts.count_states(rows, today)
    by = {r["id"]: r for r in rows}
    tab = defaultdict(Counter)
    for rid, v in c["state"].items():
        tab[by[rid].get("section", "")][v] += 1
    unknown = sorted(set(tab) - {s for s, _ in SECTIONS})
    if unknown:
        raise SystemExit("score_by_section: section values not listed: %s" % ", ".join(unknown))
    head = "".join("<th>%s</th>" % esc(lab) for _, lab in COLS) + "<th>Promises</th>"
    body, tot = [], Counter()
    for s, lab in SECTIONS:
        n = sum(tab[s].values())
        tot.update(tab[s])
        body.append("<tr><td>%s (%s)</td>%s<td>%d</td></tr>" % (
            esc(lab), s, "".join("<td>%d</td>" % tab[s][k] for k, _ in COLS), n))
    n_all = sum(tot.values())
    body.append("<tr><td>All sections</td>%s<td>%d</td></tr>" % (
        "".join("<td>%d</td>" % tot[k] for k, _ in COLS), n_all))
    other = ", ".join("%d %s" % (tot[k], k.lower()) for k in OTHER if tot[k])
    html = (
        START + '<section id="score-by-section">' + chr(10)
        + "<h2>Score by section, as at %s</h2>" % counts.long_date(today) + chr(10)
        + "<p>Every promise, counted by its section in the register's data file. "
          "The register has no subject field, so this table uses its sections. "
          "Each number can be checked against <a href=\"data/entries.csv\">data/entries.csv</a>.</p>" + chr(10)
        + '<div style="overflow-x:auto"><table class="plain"><thead><tr><th>Section</th>' + head + "</tr></thead><tbody>"
        + "".join(body) + "</tbody></table></div>" + chr(10)
        + ('<p class="small">The remaining promises are %s, and are not scored.</p>' % other + chr(10) if other else "")
        + "</section>" + END + chr(10)
    )
    return html, tab, tot


def apply(text, block):
    if START in text:
        a, b = text.index(START), text.index(END) + len(END)
        if text[b:b + 1] == chr(10):
            b += 1
        return text[:a] + block + text[b:]
    anchor = "<p>Every result since the register began"
    if text.count(anchor) != 1:
        raise SystemExit("score_by_section: anchor line not found exactly once on scored.html")
    return text.replace(anchor, block + anchor, 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    rows = counts.read_csv(root / "data" / "entries.csv")
    block, tab, tot = table(rows, today)
    p = root / "scored.html"
    old = p.read_text(encoding="utf-8")
    new = apply(old, block)
    if a.write and new != old:
        p.write_text(new, encoding="utf-8")
    print("SCORE BY SECTION %s: %s" % ("WROTE" if a.write and new != old else "DRY" if not a.write else "UNCHANGED",
                                     "; ".join("%s %d" % (s, sum(tab[s].values())) for s, _ in SECTIONS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
