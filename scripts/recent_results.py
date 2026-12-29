#!/usr/bin/env python3
"""The "20 most recent results" list on scored.html, rebuilt from
data/entries.csv on every stamp (Barry go t5731u, 23 December 2026).
Until now the list was written once and stayed frozen at 17 November 2026.
Display only: never writes entries.csv.

Each scoring entry (status starting SCORED) is one result, dated by the
date in its status. Newest first; ties broken by id, descending. The line
shows the promise's own test (its PASS clause), the result and the source.
The result label follows the promise's state on the front page (Passed,
Failed, Recorded as fact), so the counts agree with the rest of the site.
"""
from __future__ import annotations

import csv, datetime as dt, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

MONTHS = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
LEAD_RE = re.compile(
    r"<p>The \d+ most recent results, newest first: .*?</p><ul class=\"list\">\n.*?\n</ul>(?=<!-- SCORE-BY-SECTION -->|\n?<p>Every result since)",
    re.S)
N = 20


def esc(s):
    return (str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def scored_iso(status):
    m = re.search(r"SCORED (\d{1,2}) ([A-Z][a-z]{2}) (\d{4})", status or "")
    if not m or m[2] not in MONTHS:
        return ""
    return dt.date(int(m[3]), MONTHS[m[2]], int(m[1])).isoformat()


def pass_clause(test):
    t = (test or "").strip()
    m = re.search(r"\bPASS(?: \([^)]*\))?:\s*", t)
    rec = re.search(r"Recorded, not (?:scored PASS or FAILED|PASS/FAILED):\s*", t)
    if rec and (not m or rec.start() < m.start()):
        # Use the text after the "Recorded, not scored" label only when it says
        # something; otherwise keep the description before the label.
        if len(t[rec.end():].strip()) >= 40 or not t[:rec.start()].strip():
            t = t[rec.end():]
        else:
            t = t[:rec.start()].strip()
    elif m:
        t = t[m.end():]
    t = re.split(r"\s+FAILED:", t, maxsplit=1)[0].strip()
    if len(t) > 320:
        cut = t[:318].rsplit(" ", 1)[0].rstrip(",;:(")
        t = cut + " ..."
    return t[:1].upper() + t[1:]


def results(root: Path, today: str):
    rows = counts.read_csv(root / "data" / "entries.csv")
    by = {r["id"]: r for r in rows}
    state = counts.count_states(rows, today)["state"]
    ann = {}
    ap = root / "data" / "row-annotations.csv"
    if ap.is_file():
        with ap.open(encoding="utf-8-sig", newline="") as fh:
            for a in csv.DictReader(fh):
                ann[a["id"]] = (a.get("primary_source_url") or "").strip()
    out = []
    gone = {counts.corrects(r) for r in rows} - {""}
    for r in rows:
        st = (r.get("status") or "").strip()
        if not st.upper().startswith("SCORED") or r["id"] in gone or counts.retired_for(r):
            continue
        pid = (r.get("supersedes_id") or "").strip() or (r.get("follows_id") or "").strip() or r["id"]
        p = by.get(pid, r)
        ps = state.get(pid)
        up = st.upper()
        if ps == "PASS":
            kind = "passed"
        elif ps == "FAILED":
            kind = "failed"
        elif ps == "Recorded":
            kind = "recorded"
        elif "DELIVERED LATE" in up:
            kind = "late"
        elif "FAIL" in up:
            kind = "failed"
        elif "PASS" in up:
            kind = "passed"
        else:
            kind = "recorded"
        src = ann.get(r["id"]) or ""
        if not src:
            m = re.search(r"https?://[^\s]+", r.get("measure") or "")
            src = m[0].rstrip(").,;") if m else ""
        layer = ""
        m = re.search(r"blocking layer:\s*(.+)\)\s*$", st, re.I)
        if m:
            layer = m[1]
        out.append(dict(date=scored_iso(st), sid=r["id"], pid=pid, kind=kind,
                        test=pass_clause(p.get("test")), src=src, layer=layer,
                        watch=(p.get("section") == "WATCH")))
    out.sort(key=lambda x: (x["date"], x["sid"]), reverse=True)
    return out[:N]


LABEL = {"passed": "Passed", "failed": "Failed", "recorded": "Recorded as fact",
         "late": "Delivered late"}


def block(root: Path, today: str) -> str:
    top = results(root, today)
    n = {k: sum(1 for x in top if x["kind"] == k) for k in LABEL}
    parts = ["%d passed" % n["passed"], "%d failed" % n["failed"]]
    if n["recorded"]:
        parts.append("%d recorded as fact" % n["recorded"])
    if n["late"]:
        parts.append("%d delivered late" % n["late"])
    tally = ", ".join(parts[:-1]) + " and " + parts[-1]
    lines = ["<p>The %d most recent results, newest first: %s. Each line is the test in the "
             "register's words, the result and the official source it was scored from.</p>"
             "<ul class=\"list\">" % (len(top), tally)]
    for x in top:
        watch = ", an outside file we watch" if x["watch"] else ""
        layer = (" Where it stuck: %s." % esc(x["layer"])) if x["kind"] == "failed" and x["layer"] else ""
        src = (' <a href="%s">Source</a>.' % esc(x["src"])) if x["src"] else ""
        lines.append('<li><span class="tag %s">%s</span>%s: %s\n<span class="meta"><a href="index.html#row-%s">%s</a>%s.%s%s</span></li>'
                     % (x["kind"], LABEL[x["kind"]], esc(counts.long_date(x["date"])), esc(x["test"]),
                        esc(x["pid"]), esc(x["pid"]), watch, layer, src))
    lines.append("</ul>")
    return "\n".join(lines)


def apply(text: str, root: Path, today: str) -> str:
    new, k = LEAD_RE.subn(lambda m: block(root, today), text, count=1)
    if k != 1:
        raise SystemExit("recent_results: could not find the recent-results list on scored.html")
    return new


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    p = root / "scored.html"
    old = p.read_text(encoding="utf-8")
    new = apply(old, root, today)
    if a.write and new != old:
        p.write_text(new, encoding="utf-8")
    top = results(root, today)
    print("RECENT RESULTS %s: %d results, newest %s" % (
        "WROTE" if a.write and new != old else "DRY" if not a.write else "UNCHANGED",
        len(top), top[0]["date"] if top else "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
# fix-pack-2026-12-29 (go t6251s30746)
