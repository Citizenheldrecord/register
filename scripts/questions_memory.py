#!/usr/bin/env python3
"""Questions memory on questions.html (Barry go t5731u, 23 December 2026).

Lists every register question posted on X, read from the desk ship log
(/workspace/sovereign-realism/reports/SHIP-LOG.csv, post and x_post lines that
record a register question, as tools/check_question_cards.py reads them), next
to its row's result in data/entries.csv. Display only: never writes entries.csv.

The block sits between <!-- QUESTIONS-MEMORY --> and <!-- /QUESTIONS-MEMORY -->,
after the week's question list. Idempotent.

  python3 scripts/questions_memory.py [--root DIR] [--today YYYY-MM-DD] [--ship-log FILE] [--write]
"""
from __future__ import annotations

import argparse, csv, datetime as dt, html, io, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK_TOOLS = "/workspace/sovereign-realism/tools"
SHIP_LOG = "/workspace/sovereign-realism/reports/SHIP-LOG.csv"
sys.path.insert(0, DESK_TOOLS)
import check_question_cards as cqc  # noqa: E402
import check_public_page_counts as counts  # noqa: E402

START, END = "<!-- QUESTIONS-MEMORY -->", "<!-- /QUESTIONS-MEMORY -->"
MON = {m: i for i, m in enumerate(counts.MONTHS_SHORT, 1)}


def posted_date(line_time, result):
    m = re.search(r"posted (?:at )?(\d{4}-\d{2}-\d{2})", result or "")
    if m:
        return m.group(1)
    return (line_time or "")[:10]


def scored_info(rows_by_id, rows, rid):
    """(state, scoring row or None) for promise rid."""
    for r in reversed(rows):
        if r.get("supersedes_id", "").strip() == rid and r["status"].upper().startswith("SCORED"):
            return r
    return None


def result_text(state, scorer, rid):
    if scorer is not None:
        m = re.match(r"SCORED (\d{1,2} [A-Z][a-z]{2} \d{4}):\s*([A-Z]+)", scorer["status"])
        word = {"PASS": "Passed", "FAILED": "Failed", "RECORDED": "Recorded", "RETIRED": "Retired"}.get(m.group(2) if m else "", m.group(2) if m else "Scored")
        d = dt.datetime.strptime(m.group(1), "%d %b %Y").date() if m else None
        return "%s, scored %s" % (word, counts.long_date(d.isoformat()) if d else "date not read"), scorer["id"]
    if state in ("PASS", "FAILED", "Recorded"):
        return {"PASS": "Passed", "FAILED": "Failed", "Recorded": "Recorded"}[state], rid
    if state == "Due":
        return "Past its date, not yet scored", ""
    if state == "Replaced":
        return "Replaced by a later entry", ""
    return "Not yet scored", ""


def build(root: Path, today: str, ship_log: str):
    rows = counts.read_csv(root / "data" / "entries.csv")
    by = {r["id"]: r for r in rows}
    state = counts.count_states(rows, today)["state"]
    ids = cqc.base_ids(by)
    ship_text = open(ship_log, encoding="utf-8").read()
    times = {}
    for r in csv.reader(io.StringIO(ship_text)):
        if len(r) >= 4 and r[1].strip() in ("post", "x_post"):
            times.setdefault(r[0], (r[3], r[4] if len(r) > 4 else ""))
    page = (root / "questions.html").read_text(encoding="utf-8")
    items, unmatched = [], []
    for p in cqc.question_posts(ship_text):
        rid = cqc.resolve_row(p, ids, "/workspace/sovereign-realism")
        if not rid:
            unmatched.append(p["job"])
            continue
        lt, res = times.get(p["job"], ("", ""))
        pdate = posted_date(lt, res)
        q = ""
        m = re.search(r'<li id="q-' + re.escape(rid) + r'"><p><strong>(.*?)</strong>', page, re.S)
        if m:
            q = m.group(1)
        scorer = scored_info(by, rows, rid)
        rtext, sid = result_text(state.get(rid), scorer, rid)
        url = p["url"]
        items.append(dict(rid=rid, pdate=pdate, q=q, rtext=rtext, sid=sid, url=url))
    items.sort(key=lambda x: (x["pdate"], x["rid"]))
    lis = []
    for x in items:
        pd = counts.long_date(x["pdate"]) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x["pdate"]) else x["pdate"]
        rowlink = '<a href="index.html#row-%s">%s</a>' % (html.escape(x["rid"]), html.escape(x["rid"]))
        res = html.escape(x["rtext"])
        if x["sid"]:
            res += ' (<a href="index.html#row-%s">%s</a>)' % (html.escape(x["sid"]), html.escape(x["sid"]))
        lis.append('<li><p>%s</p><span class="meta">Posted on X %s: <a href="%s">%s</a>. Row: %s. Result: %s.</span></li>'
                   % (x["q"] or html.escape(x["rid"]), html.escape(pd), html.escape(x["url"]), html.escape(x["url"]), rowlink, res))
    n_scored = sum(1 for x in items if x["sid"] or x["rtext"] in ("Passed", "Failed", "Recorded"))
    block = (START + '<section id="questions-memory">' + chr(10)
             + "<h2>Questions posted on X, and what happened next</h2>" + chr(10)
             + "<p>Every register question posted on X, oldest first, with the result of its row as at %s: %d posted, %d scored since, %d not yet scored.</p>"
             % (counts.long_date(today), len(items), n_scored, len(items) - n_scored) + chr(10)
             + '<ol class="list">' + chr(10) + (chr(10)).join(lis) + chr(10) + "</ol>" + chr(10)
             + "</section>" + END + chr(10))
    return block, items, unmatched


def apply(text, block):
    if START in text:
        a, b = text.index(START), text.index(END) + len(END)
        if text[b:b + 1] == chr(10):
            b += 1
        return text[:a] + block + text[b:]
    m = re.search(r'<ol class="questions">.*?</ol>' + chr(10) + "?", text, re.S)
    if not m:
        raise SystemExit("questions_memory: question list not found on questions.html")
    return text[:m.end()] + block + text[m.end():]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--ship-log", default=SHIP_LOG)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    block, items, unmatched = build(root, today, a.ship_log)
    p = root / "questions.html"
    old = p.read_text(encoding="utf-8")
    new = apply(old, block)
    if a.write and new != old:
        p.write_text(new, encoding="utf-8")
    print("QUESTIONS MEMORY %s: %d posted questions matched to rows%s" % (
        "WROTE" if a.write and new != old else "DRY" if not a.write else "UNCHANGED", len(items),
        "; row not readable for " + ", ".join(unmatched) if unmatched else ""))
    for x in items:
        print("  %s  %-28s %s" % (x["pdate"], x["rid"], x["rtext"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
# fix-pack-2026-12-29 (go t6251s30746)
