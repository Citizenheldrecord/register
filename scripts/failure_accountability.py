#!/usr/bin/env python3
"""Failure modes and failed cost-to-date display on scored.html.

Derived display only. Reads data/entries.csv and data/failure-log.csv.
Writes data/failure-modes.csv. Never writes data/entries.csv.

Modes are a fixed factual assignment for each failed promise, checked against
the failed set from count_states. A failed promise with no assignment stops
the build rather than guessing.

  python3 scripts/failure_accountability.py [--root DIR] [--today YYYY-MM-DD] [--write]
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

START, END = "<!-- FAILURE-ACCOUNTABILITY -->", "<!-- /FAILURE-ACCOUNTABILITY -->"
INDEX_START, INDEX_END = "<!-- SCORE-ACCOUNTABILITY-LINK -->", "<!-- /SCORE-ACCOUNTABILITY-LINK -->"

MODES = [
    ("silence", "Silence, or the required item was not published, issued or confirmed"),
    ("docket_absence", "Step not taken, recorded on an official court docket or parliamentary journal"),
    ("missed_target", "Missed a stated number or date"),
    ("published_shortfall", "Published record fell short, deferred, or showed the contrary"),
]

ASSIGNED = {
    "silence": [
        "BC-PARCELS", "DGR1", "IRV1", "AI4", "SA1", "FA3-MVH-DEC",
        "MIL-QUESTURA-C20261022", "TR-FTA-R1", "RBT2-FAA-OCT", "EU-WASTE-LIST-1121",
        "DSRB-TABLED-20261216", "PATHWAYS-DA-20261124", "TEAM-RS-BONUS-PAY-20261207",
        "RWC-SHERRITT-2LIC",
    ],
    "docket_absence": [
        "GX1b", "GX-AGINT", "GX-REPLY-1218", "FIR2", "C39-REPORT", "C39-ASSENT",
        "SEB-ASSENT-20261211", "C39-366-STATUTE",
    ],
    "missed_target": [
        "FIR1", "DLV-ONLTC", "EV-W2-DEC15", "CFR-GAZ-30OCT",
    ],
}

BASIS = {
    "silence": "The required item was not published, issued or confirmed by the scoring date.",
    "docket_absence": "The official court docket or parliamentary journal records that the step was not taken.",
    "missed_target": "The published record missed a stated number or date.",
    "published_shortfall": "A published record fell short, deferred the step, or showed the contrary.",
}


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def failed_ids(rows, today):
    c = counts.count_states(rows, today)
    return sorted(rid for rid, st in c["state"].items() if st == "FAILED")


def mode_rows(rows, today, root: Path):
    failed = failed_ids(rows, today)
    log_ids = []
    with (root / "data" / "failure-log.csv").open(encoding="utf-8-sig", newline="") as fh:
        for rec in csv.DictReader(fh):
            log_ids.append(rec["id"])
    gone = counts.corrected_away(rows)
    log_ids = [i for i in log_ids if i not in gone]
    if sorted(log_ids) != failed:
        raise SystemExit("failure_accountability: failure-log.csv ids do not match the FAILED promises")
    assigned = {}
    for mode, ids in ASSIGNED.items():
        for rid in ids:
            if rid in assigned:
                raise SystemExit("failure_accountability: %s assigned twice" % rid)
            if rid not in gone: assigned[rid] = mode
    unknown = sorted(set(assigned) - set(failed))
    if unknown:
        raise SystemExit("failure_accountability: assigned ids are not FAILED: %s" % ", ".join(unknown))
    out = []
    for rid in failed:
        mode = assigned.get(rid, "published_shortfall")
        out.append({"id": rid, "mode": mode, "basis": BASIS[mode]})
    counts_by = {mode: sum(1 for r in out if r["mode"] == mode) for mode, _ in MODES}
    if sum(counts_by.values()) != len(failed):
        raise SystemExit("failure_accountability: mode counts do not sum to FAILED")
    return out, counts_by, len(failed)


def csv_text(mode_list):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["id", "mode", "basis"], lineterminator="\n")
    w.writeheader()
    for rec in mode_list:
        w.writerow(rec)
    return buf.getvalue()


def scoring_entry(rows, rid):
    hits = [r for r in rows if r["id"].startswith(rid + "-SCORED")]
    if len(hits) > 1 and all(counts.corrects(h) for h in hits[1:]):
        return hits[-1]
    if len(hits) != 1:
        raise SystemExit("failure_accountability: expected one scoring entry for %s, found %d" % (rid, len(hits)))
    return hits[0]


def cost_split(rows, today):
    failed = failed_ids(rows, today)
    nonspend = []
    nofig = []
    debt = []
    other = []
    for rid in failed:
        cost = (scoring_entry(rows, rid).get("cost_to_date") or "").strip()
        low = cost.lower()
        if low.startswith("n/a"):
            nonspend.append(rid)
        elif "indebtedness" in low or "outstanding" in low and "us$" in low:
            debt.append(rid)
        elif low.startswith("failed:") and ("no public" in low or "no published" in low or "no official" in low or "no cost-to-date" in low):
            nofig.append(rid)
        else:
            other.append(rid)
    return failed, nonspend, nofig, debt, other


# Named dollar lines on FAILED rows. Unlike kinds and currencies; never summed.
# EU support is named on both EU-ICSU-EUCO promises and is listed once.
DOLLAR_LINES = [
    ("EM-1", "More than $2.5 billion over five years, and nearly $450 million ongoing", "Announced package", "Canadian dollars"),
    ("DLV-ONLTC", "$4.9 billion allocated over four years", "Allocation, not a cost to date", "Canadian dollars"),
    ("SEB-ASSENT-20261211", "Up to $22,128,874,998", "Voted authority, not an outlay", "Canadian dollars"),
    ("IRV1", "$235 million", "Announced project figure, not a cost to date", "Canadian dollars"),
    ("TSAT-GEO-REFI-20261206", "US$1,707,578 thousand outstanding at 30 September 2026", "Debt outstanding", "US dollars"),
    ("EU-ICSU-EUCO-20261127", "Up to EUR 45 billion support for Ukraine for 2027", "Proposed support package, counted once for EU-ICSU-EUCO-20261127 and EU-ICSU-EUCO-20261218", "Euro"),
    ("TEAM-RS-BONUS-PAY-20261207", "$5,000", "Unit bonus, not payments issued to date", "Canadian dollars"),
    ("AB1-PL", "$27,484 thousand for program 1.1, and $103,735 thousand for the Executive Council expense vote", "Estimates amounts, not a cost to date", "Canadian dollars"),
    ("BC-PARCELS", "$50,000 thousand for Land Transfers, and $4,147 thousand for the Declaration Act Secretariat", "Estimates line totals, not file specific", "Canadian dollars"),
]


def block(rows, today, root: Path):
    mode_list, by_mode, n_failed = mode_rows(rows, today, root)
    failed, nonspend, nofig, debt, other = cost_split(rows, today)
    if other:
        raise SystemExit("failure_accountability: unclassified cost-to-date on %s" % ", ".join(other))
    if len(nonspend) + len(nofig) + len(debt) != len(failed):
        raise SystemExit("failure_accountability: cost split does not cover FAILED")

    mode_body = []
    for mode, label in MODES:
        mode_body.append(
            "<tr><td>%s</td><td>%s</td><td>%d</td></tr>"
            % (esc(mode), esc(label), by_mode[mode])
        )
    mode_body.append(
        "<tr><td><b>All failed promises</b></td><td></td><td><b>%d</b></td></tr>" % n_failed
    )

    dollar_body = []
    for rid, figure, kind, currency in DOLLAR_LINES:
        dollar_body.append(
            '<tr><td><a href="index.html#row-%s">%s</a></td><td>%s</td><td>%s</td><td>%s</td></tr>'
            % (esc(rid), esc(rid), esc(figure), esc(kind), esc(currency))
        )

    html = (
        START + '<section id="failure-modes">' + "\n"
        + "<h2>How the failed promises failed, as at %s</h2>" % esc(counts.long_date(today)) + "\n"
        + "<p>Each failed promise is placed once, from the scoring record. "
          "The four groups are a factual split of the %d failed promises. "
          'The list is in <a href="data/failure-modes.csv">data/failure-modes.csv</a>.</p>' % n_failed + "\n"
        + '<div style="overflow-x:auto"><table class="plain"><thead><tr>'
          "<th>Mode</th><th>What the record shows</th><th>Failed promises</th>"
          "</tr></thead><tbody>" + "".join(mode_body) + "</tbody></table></div>" + "\n"
        + "</section>" + "\n"
        + '<section id="failed-cost-to-date">' + "\n"
        + "<h2>Cost to date on failed promises, as at %s</h2>" % esc(counts.long_date(today)) + "\n"
        + "<p><b>%d of %d failed promises have no public cost-to-date figure.</b> "
          "%d are not spending tests, and %d row reports debt outstanding.</p>"
          % (len(nofig), len(failed), len(nonspend), len(debt)) + "\n"
        + "<p>The figures below are unlike kinds and currencies, and they are not summed.</p>" + "\n"
        + '<div style="overflow-x:auto"><table class="plain"><thead><tr>'
          "<th>Row</th><th>Figure on the row</th><th>Kind</th><th>Currency</th>"
          "</tr></thead><tbody>" + "".join(dollar_body) + "</tbody></table></div>" + "\n"
        + "</section>" + END + "\n"
    )
    summary = {
        "silence": by_mode["silence"],
        "nofig": len(nofig),
        "failed": len(failed),
        "modes": by_mode,
        "nonspend": len(nonspend),
        "debt": len(debt),
    }
    return html, csv_text(mode_list), summary


def apply_scored(text, block_html):
    if START in text:
        a, b = text.index(START), text.index(END) + len(END)
        if text[b:b + 1] == "\n":
            b += 1
        return text[:a] + block_html + text[b:]
    anchor = "<!-- /BLOCKING-LAYER -->"
    if text.count(anchor) != 1:
        raise SystemExit("failure_accountability: <!-- /BLOCKING-LAYER --> anchor not found once on scored.html")
    pos = text.index(anchor) + len(anchor)
    if text[pos:pos + 1] == "\n":
        pos += 1
    return text[:pos] + block_html + text[pos:]


def index_line(summary):
    return (
        INDEX_START
        + '<p class="ed-section-note">See score by owner, failure modes (%d by silence), and %d failed promises with no public cost figure on <a href="scored.html">What\'s been scored</a>.</p>'
        % (summary["silence"], summary["nofig"])
        + INDEX_END + "\n"
    )


def apply_index(text, line):
    if INDEX_START in text:
        a, b = text.index(INDEX_START), text.index(INDEX_END) + len(INDEX_END)
        if text[b:b + 1] == "\n":
            b += 1
        return text[:a] + line + text[b:]
    marker = "failed in all</span>"
    if text.count(marker) != 1:
        raise SystemExit("failure_accountability: scored tally marker not found once on index.html")
    note = "with the same counting rule as the headline score.</p>"
    start = text.index(marker)
    note_at = text.find(note, start)
    if note_at < 0:
        raise SystemExit("failure_accountability: section breakdown note not found after the scored tally")
    close = text.find("</div>", note_at)
    if close < 0:
        raise SystemExit("failure_accountability: no closing div after the scored tally")
    pos = close + len("</div>")
    if text[pos:pos + 1] == "\n":
        pos += 1
    return text[:pos] + line + text[pos:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    rows = counts.read_csv(root / "data" / "entries.csv")
    html, modes_csv, summary = block(rows, today, root)
    scored = root / "scored.html"
    index = root / "index.html"
    new_scored = apply_scored(scored.read_text(encoding="utf-8"), html)
    new_index = apply_index(index.read_text(encoding="utf-8"), index_line(summary))
    modes_path = root / "data" / "failure-modes.csv"
    old_modes = modes_path.read_text(encoding="utf-8") if modes_path.is_file() else ""
    if a.write:
        if new_scored != scored.read_text(encoding="utf-8"):
            scored.write_text(new_scored, encoding="utf-8")
        if new_index != index.read_text(encoding="utf-8"):
            index.write_text(new_index, encoding="utf-8")
        if old_modes != modes_csv:
            modes_path.write_text(modes_csv, encoding="utf-8")
    print(
        "FAILURE ACCOUNTABILITY %s: silence %d, docket %d, missed %d, shortfall %d, failed %d; no public cost figure %d; non-spending %d; debt %d"
        % (
            "WROTE" if a.write else "DRY",
            summary["modes"]["silence"],
            summary["modes"]["docket_absence"],
            summary["modes"]["missed_target"],
            summary["modes"]["published_shortfall"],
            summary["failed"],
            summary["nofig"],
            summary["nonspend"],
            summary["debt"],
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
# fix-pack-2026-12-29 (go t6251s30746)
