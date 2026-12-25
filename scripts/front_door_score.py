#!/usr/bin/env python3
"""Refresh the score lines on the front door page, start/index.html (Barry t5753u,
24 December 2026: "we really need to sort out this date issue!").

start/index.html was written once, on 23 December 2026, by a one-off script outside the
build (/workspace/cos447/build_front_door.py, TODAY = 2026-12-23). No build or stamp step
rewrote it afterwards, so its score line kept "As at 23 December 2026" after the
24 December upload. This script rewrites only the two score lines, from data/entries.csv,
as at the update date, with the same counts the register front page uses. The essay list and its "Essays read from the Substack feed on ..." line are
refreshed from the dated Substack archive snapshot (Barry go t5925u, 25 December 2026).
Display only: never writes entries.csv.

The same page is served at https://sovereignrealism.ca/ from the separate repository
Citizenheldrecord/sovereignrealism-home; that copy has to be updated from start/index.html
when the front door changes.

Usage: python3 scripts/front_door_score.py [--root DIR] --today YYYY-MM-DD [--dry-run]
"""
from __future__ import annotations

import argparse, hashlib, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

SCORE = re.compile(
    r"As at \d{1,2} [A-Z][a-z]+ \d{4} the register holds \d+ promises\. \d+ passed, \d+ failed and "
    r"\d+ are waiting for their date\. \d+ (?:are|is) past (?:their|its) date and not yet scored\.")
COUNTED = re.compile(
    r"Score counted \d{1,2} [A-Z][a-z]+ \d{4} from the register's data file, "
    r"https://register\.sovereignrealism\.ca/data/entries\.csv \(\d+ rows, sha256 [0-9a-f]{64}\)\.")



def _straight(s):
    return (s or "").replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')


def refresh_essays(text, today):
    """Rewrite Newest essays from the Substack archive snapshot, newest first."""
    import json, datetime as _dt
    snap = Path("/workspace/sovereign-realism/data/substack-archive-snapshot.json")
    if not snap.is_file():
        return text
    data = json.loads(snap.read_text(encoding="utf-8"))
    posts = list(data.get("posts") or [])
    posts.sort(key=lambda p: p.get("post_date") or "", reverse=True)
    cst = _dt.timezone(_dt.timedelta(hours=-6))
    items = []
    for p in posts[:8]:
        slug = p.get("slug") or ""
        title = _straight(p.get("title") or slug)
        raw = p.get("post_date") or ""
        try:
            when = _dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(cst)
            day = "%d %s %d" % (when.day, when.strftime("%B"), when.year)
        except ValueError:
            day = today
        items.append(
            '<li><a href="https://barryesharp.substack.com/p/%s">%s</a><span class="meta" style="display:block">%s</span></li>'
            % (slug, title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), day)
        )
    block = '<h2>Newest essays</h2>\n<ul class="list essays">\n' + "\n".join(items) + "\n</ul>"
    text2, n = re.subn(
        r"<h2>Newest essays</h2>\s*<ul class=\"list essays\">.*?</ul>",
        block,
        text,
        count=1,
        flags=re.S,
    )
    if n != 1:
        raise SystemExit("front_door_score: Newest essays list not found exactly once")
    long = None
    try:
        d = _dt.date.fromisoformat(today[:10])
        long = "%d %s %d" % (d.day, d.strftime("%B"), d.year)
    except ValueError:
        long = today
    text2, n2 = re.subn(
        r"Essays read from the Substack feed on \d{1,2} [A-Z][a-z]+ \d{4}\.",
        "Essays read from the Substack feed on %s." % long,
        text2,
        count=1,
    )
    if n2 != 1:
        raise SystemExit("front_door_score: essays-read stamp not found exactly once")
    return text2


def refresh(root: Path, today: str, dry: bool = False):
    page = root / "start" / "index.html"
    if not page.is_file():
        return None
    ent = root / "data" / "entries.csv"
    rows = counts.read_csv(ent)
    live = counts.live_counts(rows, today)
    st = live["state"]
    sha = hashlib.sha256(ent.read_bytes()).hexdigest()
    past = st["Due"]
    score = ("As at %s the register holds %d promises. %d passed, %d failed and %d are waiting for their date. "
             "%d %s past %s date and not yet scored." % (
                 live["long"], live["promises"], st["PASS"], st["FAILED"], st["Open"], past,
                 "is" if past == 1 else "are", "its" if past == 1 else "their"))
    counted = ("Score counted %s from the register's data file, https://register.sovereignrealism.ca/data/entries.csv "
               "(%d rows, sha256 %s)." % (live["long"], live["total"], sha))
    old = page.read_text(encoding="utf-8")
    old_for_essays = old
    new, n1 = SCORE.subn(lambda m: score, old, count=1)
    new, n2 = COUNTED.subn(lambda m: counted, new, count=1)
    if n1 != 1 or n2 != 1:
        raise SystemExit("front_door_score: score line not found exactly once in start/index.html (score=%d, counted=%d)" % (n1, n2))
    sys.path.insert(0, str(ROOT / "scripts"))
    import visual_charts
    new = visual_charts.apply_front_door(new, rows, today)
    new = refresh_essays(new, today)
    changed = new != old
    if changed and not dry:
        page.write_text(new, encoding="utf-8")
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", required=True, help="update date YYYY-MM-DD")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    ch = refresh(Path(a.root), a.today[:10], dry=a.dry_run)
    if ch is None:
        print("FRONT DOOR SCORE: no start/index.html; nothing to do")
    else:
        print("FRONT DOOR SCORE %s: as at %s; %s" % ("DRY" if a.dry_run else "OK", a.today[:10], "rewritten" if ch else "already current"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
