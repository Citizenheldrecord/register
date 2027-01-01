#!/usr/bin/env python3
"""What moved this week wire strip on start/index.html, rebuilt from
data/entries.csv and data/row-annotations.csv on every build
(Barry go t5823u, GO-1242, 24 December 2026). Display only: never writes entries.csv.

Shows the 4 most recent scored PASS/FAILED results and the 4 newest live tests
added to data/entries.csv, each linking straight to its row on the register.
Sits between <!-- FRONT-DOOR-WIRE --> and <!-- /FRONT-DOOR-WIRE --> right below
the headline count on start/index.html. Idempotent.

  python3 scripts/front_door_wire.py [--root DIR] [--today YYYY-MM-DD] [--write]
"""
from __future__ import annotations

import argparse, csv, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402
sys.path.insert(0, str(ROOT / "scripts"))
import recent_results  # noqa: E402

START, END = "<!-- FRONT-DOOR-WIRE -->", "<!-- /FRONT-DOOR-WIRE -->"
REG_BASE = "https://register.sovereignrealism.ca/"


def clean_text(s: str) -> str:
    s = (s or "").replace("\u2014", ", ").replace("\u2013", " to ")
    s = s.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("%", " per cent")
    return re.sub(r"\s+", " ", s).strip()


def esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def short_summary(text: str, limit: int = 128) -> str:
    t = clean_text(text)
    t = re.sub(r"^PASS[^:]{0,20}:\s*", "", t)
    t = re.sub(r"\s*FAILED:.*$", "", t)
    t = t.strip().rstrip(".")
    if len(t) > limit:
        t = t[: limit - 3].rstrip(" ,;:") + "..."
    return t


def load_annotations(root: Path) -> dict[str, dict[str, str]]:
    p = root / "data" / "row-annotations.csv"
    if not p.is_file():
        return {}
    with p.open(encoding="utf-8", newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f) if r.get("id")}


def wire_items(root: Path, today: str, n_scored: int = 4, n_added: int = 4):
    rows = counts.read_csv(root / "data" / "entries.csv")
    c = counts.count_states(rows, today)
    anns = load_annotations(root)

    # 1. Latest scored PASS / FAILED results from recent_results.py
    scored_all = recent_results.results(root, today)
    scored = []
    for x in scored_all:
        if x["kind"] not in ("passed", "failed", "late"):
            continue
        tag_cls = "pass" if x["kind"] in ("passed", "late") else "failed"
        tag_lab = "Passed" if x["kind"] == "passed" else ("Late pass" if x["kind"] == "late" else "Failed")
        # Use the scored result text, not the annotation summary. The summary is
        # built from the original row and can still say "scored on <future date>.
        # Status: LIVE" beside a Failed verdict (O3, scored early on 18 December 2026).
        desc = short_summary(x["test"])
        sid = x.get("sid") or ""
        if sid:
            desc = (desc + ". Scored in " + sid) if desc else ("Scored in " + sid)
        scored.append({
            "id": x["pid"],
            "tag_cls": tag_cls,
            "tag_lab": tag_lab,
            "date": "scored " + counts.long_date(x["date"]),
            "desc": desc,
            "href": REG_BASE + "#" + x["pid"],
        })
        if len(scored) >= n_scored:
            break

    # 2. Newest added LIVE promises (append-only tail of entries.csv)
    added = []
    seen = {x["id"] for x in scored}
    for r in reversed(rows):
        rid = r.get("id", "")
        if not rid or rid in seen:
            continue
        if c["state"].get(rid) not in ("Open", "Due"):
            continue
        ann = anns.get(rid, {})
        desc = short_summary(ann.get("summary") or r.get("test", ""))
        due = clean_text(r.get("scoring_date", ""))
        added.append({
            "id": rid,
            "tag_cls": "open",
            "tag_lab": "New test",
            "date": ("scores " + due) if due else "live",
            "desc": desc,
            "href": REG_BASE + "#" + rid,
        })
        seen.add(rid)
        if len(added) >= n_added:
            break

    return scored, added


def build_block(root: Path, today: str):
    scored, added = wire_items(root, today)
    items = scored + added
    lis = []
    for it in items:
        lis.append(
            '<li class="wire-item">'
            '<span class="tag %s">%s</span> '
            '<a class="wire-id" href="%s">%s</a>: %s '
            '<span class="wire-date">(%s)</span>'
            '</li>'
            % (esc(it["tag_cls"]), esc(it["tag_lab"]), esc(it["href"]),
               esc(it["id"]), esc(it["desc"]), esc(it["date"]))
        )
    html = (
        START + '<section class="wire-box" id="what-moved" aria-label="What moved this week">' + chr(10)
        + '<h3>What moved this week</h3>' + chr(10)
        + '<p class="small">Latest scored results and newest dated tests added to the register, rebuilt automatically from data/entries.csv.</p>' + chr(10)
        + '<ul class="wire-list">' + chr(10)
        + chr(10).join(lis) + chr(10)
        + '</ul>' + chr(10)
        + '</section>' + END + chr(10)
    )
    return html, items


def apply(text: str, block: str) -> str:
    if START in text:
        a, b = text.index(START), text.index(END) + len(END)
        if text[b:b + 1] == chr(10):
            b += 1
        return text[:a] + block + text[b:]
    # Insert right after the "As at ... the register holds ..." paragraph
    m = re.search(r"(<p>As at [^<]+?the register holds [^<]+?</p>\n)", text)
    if not m:
        raise SystemExit("front_door_wire: headline count paragraph not found in start/index.html")
    pos = m.end()
    return text[:pos] + block + text[pos:]


def refresh(root: Path, today: str, dry: bool = False) -> bool:
    p = root / "start" / "index.html"
    if not p.is_file():
        return False
    old = p.read_text(encoding="utf-8")
    block, _ = build_block(root, today)
    new = apply(old, block)
    if new == old:
        return False
    if not dry:
        p.write_text(new, encoding="utf-8")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    block, items = build_block(root, today)
    p = root / "start" / "index.html"
    old = p.read_text(encoding="utf-8")
    new = apply(old, block)
    if a.write and new != old:
        p.write_text(new, encoding="utf-8")
    print("FRONT DOOR WIRE %s: %d items (%s)" % (
        "WROTE" if a.write and new != old else "DRY" if not a.write else "UNCHANGED",
        len(items), ", ".join(x["id"] for x in items),
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
