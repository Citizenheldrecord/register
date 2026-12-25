#!/usr/bin/env python3
"""Blocking-layer summary table on scored.html (Barry go t5840u, 24 December 2026).
Display only: never writes data/entries.csv.

Reads every FAILED promise in data/entries.csv, extracts the blocking layer from
its closing scoring row's status field, groups the raw layers into structural
buckets whose counts sum exactly to the live FAILED total, and inserts the table
between <!-- BLOCKING-LAYER --> and <!-- /BLOCKING-LAYER --> on scored.html.
"""
from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
sys.path.insert(0, str(ROOT / "scripts"))
import check_public_page_counts as counts  # noqa: E402
import regcore as rc  # noqa: E402

START = "<!-- BLOCKING-LAYER -->"
END = "<!-- /BLOCKING-LAYER -->"

# Ordered bucket rules (first match wins). Every FAILED row must match one bucket.
LAYER_RULES = [
    ("Political choice", [r"^political choice\b"]),
    ("Layer not shown by a primary source", [r"^layer not shown by a primary source"]),
    ("Parliament and legislative process", [
        r"^statute\b", r"^senate stage\b", r"legislative committee",
        r"legislative drafting", r"committee report presented", r"national assembly",
        r"parliament",
    ]),
    ("Financing and commercial / offtake", [
        r"^financing\b", r"^offtake\b",
    ]),
    ("Official text, confirmation or consolidation absent", [
        r"^consolidation\b", r"^official confirmation\b", r"^official text\b",
        r"^dated signed text\b", r"^pmo or gac shenzhen record",
        r"^signed definitive agreements",
    ]),
    ("Executive and cabinet", [
        r"^executive\b", r"^governor in council\b", r"^european council\b",
        r"^european commission\b",
    ]),
    ("Regulation and conditions", [
        r"^regulation\b", r"^regulatory/conditions\b",
    ]),
    ("Courts and filings", [
        r"^courts?\b", r"attorney general of ontario.*scc 42200",
    ]),
    ("Private operations, agreements and supply", [
        r"^private company operations\b", r"^private agreement\b",
        r"^workforce supply\b",
    ]),
]

COMPILED = [(lab, [re.compile(p, re.I) for p in pats]) for lab, pats in LAYER_RULES]
OTHER_LABEL = "Other blocking layer"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def classify(raw_layer: str) -> str:
    s = (raw_layer or "").strip()
    for label, pats in COMPILED:
        if any(p.search(s) for p in pats):
            return label
    return OTHER_LABEL


def extract_layer(status: str) -> str:
    m = re.search(r"blocking layer:\s*(.+)\)\s*$", status or "", re.I)
    if m:
        return m.group(1).strip()
    return "layer not shown by a primary source"


def table(rows, iso: str):
    c = rc.count_states(rows, iso)
    byid = {r["id"]: r for r in rows}
    closers = rc.closed_by(rows)
    failed_ids = [rid for rid, st in c["state"].items() if st == "FAILED"]
    total_failed = len(failed_ids)

    buckets = collections.Counter()
    for rid in failed_ids:
        sc = closers.get(rid)
        if isinstance(sc, str):
            sc_row = byid[sc]
        elif isinstance(sc, list):
            sc_row = sc[-1]
        elif isinstance(sc, dict):
            sc_row = sc
        else:
            sc_row = byid[rid]
        raw = extract_layer(sc_row.get("status", ""))
        buckets[classify(raw)] += 1

    if sum(buckets.values()) != total_failed:
        raise SystemExit(
            f"blocking_layer: bucket sum {sum(buckets.values())} != FAILED total {total_failed}"
        )

    ordered = sorted(buckets.items(), key=lambda kv: (-kv[1], kv[0]))
    long_date = rc.long_date(iso)

    trs = []
    for label, n in ordered:
        share = (100.0 * n / total_failed) if total_failed else 0.0
        trs.append(
            f"<tr><td>{esc(label)}</td>"
            f"<td class='num'>{n}</td>"
            f"<td class='num'>{share:.1f} per cent</td></tr>"
        )
    trs.append(
        f"<tr class='total-row'><td><b>Total failed promises</b></td>"
        f"<td class='num'><b>{total_failed}</b></td>"
        f"<td class='num'><b>100.0 per cent</b></td></tr>"
    )

    block = (
        f"{START}<section id='blocking-layer' class='panel'>\n"
        f"<h2>Where failed promises stuck (blocking layer), as at {esc(long_date)}</h2>\n"
        f"<p class='small'>Every FAILED promise in data/entries.csv names the blocking layer recorded on its scoring entry. "
        f"This table totals all {total_failed} failed promises by structural layer.</p>\n"
        f"<div class='table-wrap'><table>\n"
        f"<thead><tr><th>Blocking layer</th><th class='num'>Failed</th><th class='num'>Share of failed</th></tr></thead>\n"
        f"<tbody>{''.join(trs)}</tbody>\n"
        f"</table></div>\n"
        f"</section>{END}"
    )
    return block, total_failed, ordered


def apply(html_text: str, block: str) -> str:
    if START in html_text and END in html_text:
        new, n = re.subn(
            re.escape(START) + r".*?" + re.escape(END),
            lambda m: block,
            html_text,
            count=1,
            flags=re.S,
        )
        if n == 1:
            return new
    anchor = "<!-- /SCORE-BY-OWNER -->"
    if anchor in html_text:
        return html_text.replace(anchor, anchor + "\n" + block, 1)
    raise SystemExit("blocking_layer: anchor <!-- /SCORE-BY-OWNER --> not found in scored.html")


if __name__ == "__main__":
    iso = counts.desk_today()
    rows = counts.read_csv(ROOT / "data" / "entries.csv")
    blk, tot, ordered = table(rows, iso)
    print(f"BLOCKING LAYER OK: {tot} failed promises across {len(ordered)} layers")
    for lab, n in ordered:
        print(f"  {n:2d}  {lab}")
