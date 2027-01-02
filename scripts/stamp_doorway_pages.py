#!/usr/bin/env python3
"""Restamp the six doorway pages from data/entries.csv and data/row-method.csv
(Barry go t3972s19490, GO-0704). Display only: never writes entries.csv.

Called from scripts/build_register.py after a non-draft build, and from
scripts/preflight.sh before check_public_page_counts, so the pages ride every
upload and stay aligned with the live row count and sha.
"""
from __future__ import annotations

import argparse, datetime as dt, hashlib, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK = Path("/workspace/sovereign-realism")
sys.path.insert(0, str(DESK / "tools"))
import check_public_page_counts as counts
sys.path.insert(0, str(ROOT / "scripts"))
import score_by_section  # noqa: E402  (Barry go t5731u, 23 December 2026)
import questions_memory  # noqa: E402  (Barry go t5731u, 23 December 2026)
import recent_results  # noqa: E402  (Barry go t5731u, 23 December 2026)
import score_by_owner  # noqa: E402  (Barry go t5823u, 24 December 2026)
import failure_accountability  # noqa: E402
import front_door_wire  # noqa: E402  (Barry go t5823u, 24 December 2026)
import beats_page  # noqa: E402  (Barry go t5823u, 24 December 2026)
import blocking_layer  # noqa: E402  (Barry go t5840u, 24 December 2026)
import build_feeds  # noqa: E402  (Barry go t5840u, 24 December 2026)
import build_intake  # noqa: E402  (Barry go t5840u, 24 December 2026)
import visual_charts  # noqa: E402  (Barry go t5859u, 24 December 2026)
import site_chrome  # noqa: E402  (Barry go t5968u, 26 December 2026)

DOORWAY_PAGES = (
    "what.html",
    "how.html",
    "coming-up.html",
    "scored.html",
    "register.html",
    "method.html",
    "plain-english.html",
)

CST = dt.timezone(dt.timedelta(hours=-6), "CST")


def now_cst():
    return dt.datetime.now(CST)


def stamp_text(when=None):
    when = when or now_cst()
    return when.strftime("%Y-%m-%d %H:%M CST")


def load_live(root: Path, today: str):
    ent = root / "data" / "entries.csv"
    raw = ent.read_bytes()
    rows = counts.read_csv(ent)
    method = counts.read_csv(root / "data" / "row-method.csv") if (root / "data" / "row-method.csv").is_file() else None
    live = counts.live_counts(rows, today, method)
    live["file_sha"] = hashlib.sha256(raw).hexdigest()
    return live


def _sub(text, pat, repl, flags=0, required=True, name=""):
    new, n = re.subn(pat, repl, text, count=1, flags=flags)
    if required and n != 1:
        raise SystemExit("stamp_doorway_pages: failed to replace %s (matches=%d)" % (name or pat, n))
    return new, n



# ---------------------------------------------------------------------------
# "What's coming up" lists, rebuilt from data/entries.csv on every stamp
# (Barry go t5731u, 23 December 2026). Until now the stamp rewrote only the
# heading count and the window date on coming-up.html; the lists themselves
# were written once, on 21 November 2026, and stayed frozen, so scored
# promises stayed on the page. Display only: never writes entries.csv.
# ---------------------------------------------------------------------------

ISO_DAY = r"\d{4}-\d{2}-\d{2}"


def _esc(s):
    return (str(s if s is not None else "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def _short_date(iso):
    d = dt.date.fromisoformat(iso)
    return "%d %s %d" % (d.day, counts.MONTHS_SHORT[d.month - 1], d.year)


def coming_up_sets(root: Path, today: str):
    """(overdue, soon, ten) rows, using the same states as the front page counts."""
    rows = counts.read_csv(root / "data" / "entries.csv")
    state = counts.count_states(rows, today)["state"]
    byid = {r["id"]: r for r in rows}
    end = (dt.date.fromisoformat(today) + dt.timedelta(days=30)).isoformat()
    key = lambda r: (r.get("sort_date") or "", r["id"])
    overdue = sorted((byid[i] for i, v in state.items() if v == "Due"), key=key)
    soon = sorted((byid[i] for i, v in state.items()
                   if v == "Open" and today <= (byid[i].get("sort_date") or "") <= end), key=key)
    ten = []
    pe = root / "plain-english.html"
    if pe.is_file():
        m = re.search(r"<h2>Ten to watch</h2>(.*?)</ol>", pe.read_text(encoding="utf-8"), re.S)
        if m:
            for rid in re.findall(r'data-id="([^"]+)"', m.group(1)):
                if rid in byid and state.get(rid) == "Open":
                    ten.append(byid[rid])
    return overdue, soon, ten


def _coming_item(r):
    watch = ", an outside file we watch" if r.get("section") == "WATCH" else ""
    return ('<li>%s\n<span class="meta"><a href="index.html#row-%s">%s</a>%s. Owner: %s.</span></li>'
            % (_esc(r.get("test", "").strip()), _esc(r["id"]), _esc(r["id"]), watch,
               _esc((r.get("owner") or "").strip().rstrip("."))))


def _by_date(rows):
    if not rows:
        return "<p>None.</p>"
    out, cur = [], None
    for r in rows:
        d = r.get("sort_date") or ""
        if d != cur:
            if cur is not None:
                out.append("</ul>")
            out.append('<p class="date">%s</p><ul class="list">' % _esc(counts.long_date(d)))
            cur = d
        out.append(_coming_item(r))
    out.append("</ul>")
    return "\n".join(out)


def _ten_item(r):
    d = r.get("sort_date") or ""
    ok = re.fullmatch(ISO_DAY, d) and not d.startswith("9999")
    when = ("Scored on %s. " % _esc(counts.long_date(d))) if ok else ""
    return ('<li><span class="tag open">open</span>%s\n<span class="meta">%s<a href="index.html#row-%s">%s</a>. '
            'Owner: %s.</span></li>' % (_esc(r.get("test", "").strip()), when, _esc(r["id"]), _esc(r["id"]),
                                       _esc((r.get("owner") or "").strip().rstrip("."))))


def rebuild_coming_up(text: str, root: Path, today: str) -> str:
    overdue, soon, ten = coming_up_sets(root, today)
    if overdue:
        past = "<p>" + ", ".join('%s (<a href="index.html#row-%s">%s</a>)' % (
            _esc(_short_date(r["sort_date"])), _esc(r["id"]), _esc(r["id"])) for r in overdue) + ".</p>"
    else:
        past = "<p>None.</p>"
    text, _ = _sub(text, r"(<h2>Past their date, not yet scored</h2>\n).*?(\n<h2>Next 30 days \(\d+\)</h2>)",
                   lambda m: m.group(1) + past + m.group(2), flags=re.S, name="past-date list on coming-up.html")
    text, _ = _sub(text, r"(<h2>Next 30 days \(\d+\)</h2>\n).*?(\n<h2>Ten to watch</h2>)",
                   lambda m: m.group(1) + _by_date(soon) + m.group(2), flags=re.S, name="next-30 list on coming-up.html")
    if ten:
        text, _ = _sub(text, r'(<h2>Ten to watch</h2>.*?<ol class="list">\n).*?(\n</ol>)',
                       lambda m: m.group(1) + "\n".join(_ten_item(r) for r in ten) + m.group(2),
                       flags=re.S, name="ten to watch on coming-up.html")
    return text


def stamp_page(name: str, text: str, live: dict, built: str, update_id: str = '', root: Path = ROOT) -> str:
    sha = live["file_sha"]
    n = live["total"]
    letter = " (update %s)" % update_id if update_id else ""
    built_line = (
        "Built %s%s from the register's data file, "
        "https://register.sovereignrealism.ca/data/entries.csv "
        "(%d rows, sha256 %s), as at %s. Display only: it changes no entry."
        % (built, letter, n, sha, live["long"])
    )
    built_pat = (
        r"Built \d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}\s*CST)?(?:\s+\(update \d{4}-\d{2}-\d{2}[a-z]?\))? "
        r"from the register's data file,\s*"
        r"https://(?:citizenheldrecord\.github\.io/register|register\.sovereignrealism\.ca)/data/entries\.csv\s*"
        r"\(\d+ rows, sha256 [0-9a-fA-F]{64}\), as at [^.]+\. Display only: it changes no entry\."
    )
    text, k = _sub(text, built_pat, built_line, required=False, name="Built line in " + name)
    if k != 1:
        if name == "method.html":
            snippet = '<p class="small">' + built_line + '</p>\n'
            if "</main>" in text:
                text = text.replace("</main>", snippet + "</main>", 1)
            else:
                text = text + "\n" + snippet
        else:
            raise SystemExit("stamp_doorway_pages: no Built line on %s" % name)

    if name == "what.html":
        text, _ = _sub(
            text,
            r"As at \d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December) \d{4} "
            r"the register holds \d+ promises\. \d+ passed, \d+ failed and \d+ are waiting for their date\.",
            "As at %s the register holds %d promises. %d passed, %d failed and %d are waiting for their date."
            % (live["long"], live["promises"], live["state"]["PASS"], live["state"]["FAILED"], live["state"]["Open"]),
            name="promises sentence in what.html",
        )

    if name == "scored.html":
        text, _ = _sub(
            text,
            r"Every result since the register began, \d+ passed and \d+ failed in all,",
            "Every result since the register began, %d passed and %d failed in all,"
            % (live["state"]["PASS"], live["state"]["FAILED"]),
            name="passed/failed in all on scored.html",
        )

    if name == "register.html":
        def repl_copy(m):
            open_tag = m.group(1) or ""
            close_tag = m.group(2) or ""
            return "This copy: %d rows, sha256 %s%s%s" % (n, open_tag, sha, close_tag)
        new, k = re.subn(
            r"This copy: \d+ rows, sha256 (<code[^>]*>)?[0-9a-fA-F]{64}(</code>)?",
            repl_copy,
            text,
            count=1,
        )
        if k != 1:
            raise SystemExit("stamp_doorway_pages: failed to replace This copy line on register.html")
        text = new

    if name == "coming-up.html":
        text = rebuild_coming_up(text, Path(root), live["iso"])
        _crows = counts.read_csv(Path(root) / "data" / "entries.csv")
        text = visual_charts.apply_coming_up_timeline(text, _crows, live["iso"])
        text, _ = _sub(
            text,
            r"These are the promises due to be scored in the next 30 days, to [^,]+, in date order\.",
            "These are the promises due to be scored in the next 30 days, to %s, in date order." % live["end_long"],
            name="next-30 window on coming-up.html",
        )
        text, _ = _sub(
            text,
            r"Next 30 days \(\d+\)",
            "Next 30 days (%d)" % live["soon"],
            name="Next 30 days count on coming-up.html",
        )

    if name == "method.html":
        if "method" not in live:
            raise SystemExit("stamp_doorway_pages: row-method.csv is required to restamp method.html")
        m = live["method"]
        p = live["method_pct"]
        text, _ = _sub(
            text,
            r"Of the \d+ rows in the method side-file on \d{1,2} [A-Z][a-z]{2} \d{4}, "
            r"\d+ \(\d+\.\d+ per cent\) carry a desk-default date, "
            r"\d+ \(\d+\.\d+ per cent\) a government date, "
            r"\d+ \(\d+\.\d+ per cent\) a statutory date, and "
            r"\d+ \(\d+\.\d+ per cent\) a date basis that is not recorded\.",
            "Of the %d rows in the method side-file on %s, "
            "%d (%s per cent) carry a desk-default date, "
            "%d (%s per cent) a government date, "
            "%d (%s per cent) a statutory date, and "
            "%d (%s per cent) a date basis that is not recorded."
            % (live["method_total"], live["short"],
               m["desk-default"], p["desk-default"],
               m["government"], p["government"],
               m["statutory"], p["statutory"],
               m["not recorded"], p["not recorded"]),
            name="method date-basis counts",
        )
        text, _ = _sub(
            text,
            r"Counts on this page were computed on \d{1,2} [A-Z][a-z]{2} \d{4} from data/row-method\.csv \(\d+ rows\)\.",
            "Counts on this page were computed on %s from data/row-method.csv (%d rows)."
            % (live["short"], live["method_total"]),
            name="method counts-on-this-page line",
        )
        text = re.sub(r"None of the \d+ desk dates in this file", "None of the %d desk dates in this file" % m["desk-default"], text)
    if name == "scored.html":
        # "20 most recent results" list (Barry go t5731u): rebuilt from
        # data/entries.csv on every stamp, before the section table is placed.
        text = recent_results.apply(text, Path(root), live["iso"])
    if name == "scored.html":
        # Score by section (Barry go t5731u): kept current on every stamp.
        _srows = counts.read_csv(Path(root) / "data" / "entries.csv")
        block, _, _ = score_by_section.table(_srows, live["iso"])
        text = score_by_section.apply(text, block)
        oblock, _, _, _ = score_by_owner.table(_srows, live["iso"])
        text = score_by_owner.apply(text, oblock)
        bblock, _, _ = blocking_layer.table(_srows, live["iso"])
        text = blocking_layer.apply(text, bblock)
        text = visual_charts.apply_scored_charts(text, _srows, live["iso"])
        _fhtml, _fcsv, _fsum = failure_accountability.block(_srows, live["iso"], Path(root))
        text = failure_accountability.apply_scored(text, _fhtml)
    return text


def current_doorway_findings(root: Path, today: str):
    """Return FINDING lines that name one of the six doorway pages."""
    data = {"data/entries.csv": (root / "data" / "entries.csv").read_bytes()}
    rm = root / "data" / "row-method.csv"
    if rm.is_file():
        data["data/row-method.csv"] = rm.read_bytes()
    pages = {}
    for name in DOORWAY_PAGES:
        path = root / name
        if path.is_file():
            pages[name] = path.read_text(encoding="utf-8")
    findings, live, sha = counts.run(pages, data, today)
    door = [f for f in findings if any((" " + name + ":") in f or f.startswith("FINDING " + name + ":") for name in DOORWAY_PAGES)]
    return door, live, sha



SITEMAP_URLS = (
    "",
    "start/",
    "what.html",
    "how.html",
    "coming-up.html",
    "scored.html",
    "beats.html",
    "intake.html",
    "register.html",
    "method.html",
    "questions.html",
    "plain-english.html",
    "simple-view/",
    "feed.xml",
    "scoring-dates.ics",
)


def refresh_sitemap(root: Path, today: str, dry: bool = False) -> bool:
    """Keep sitemap.xml fresh with today's lastmod and all live pages and feeds."""
    base = "https://register.sovereignrealism.ca/"
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for rel in SITEMAP_URLS:
        lines.extend([
            "  <url>",
            f"    <loc>{base}{rel}</loc>",
            f"    <lastmod>{today[:10]}</lastmod>",
            "  </url>",
        ])
    lines.append("</urlset>")
    new_xml = "\n".join(lines) + "\n"
    out = root / "sitemap.xml"
    old_xml = out.read_text(encoding="utf-8") if out.is_file() else None
    changed = new_xml != old_xml
    if changed and not dry:
        out.write_text(new_xml, encoding="utf-8")
    return changed


def stamp_tree(root: Path, today: str, built: str, dry=False, force=False, update_id: str = ''):
    live = load_live(root, today)
    if not force:
        existing, _, _ = current_doorway_findings(root, today)
        letter_missing = False
        if update_id:
            needle = "update %s" % update_id
            letter_missing = any(
                needle not in (root / name).read_text(encoding="utf-8")
                for name in DOORWAY_PAGES if (root / name).is_file()
            )
        coming_stale = False
        cu = root / "coming-up.html"
        if cu.is_file():
            cur = cu.read_text(encoding="utf-8")
            coming_stale = rebuild_coming_up(cur, root, today) != cur
            _crows_chk = counts.read_csv(root / "data" / "entries.csv")
            coming_stale = coming_stale or (visual_charts.apply_coming_up_timeline(cur, _crows_chk, today) != cur)
        q_stale = False
        qp = root / "questions.html"
        if qp.is_file():
            qcur = qp.read_text(encoding="utf-8")
            q_stale = questions_memory.apply(qcur, questions_memory.build(root, today, questions_memory.SHIP_LOG)[0]) != qcur
        rr_stale = False
        sp = root / "scored.html"
        if sp.is_file():
            scur = sp.read_text(encoding="utf-8")
            rr_stale = recent_results.apply(scur, root, today) != scur
            _ob, _, _, _ = score_by_owner.table(counts.read_csv(root / "data" / "entries.csv"), today)
            sbo_stale = score_by_owner.apply(scur, _ob) != scur
            _bb, _, _ = blocking_layer.table(counts.read_csv(root / "data" / "entries.csv"), today)
            bl_stale = blocking_layer.apply(scur, _bb) != scur
            _vc_stale = visual_charts.apply_scored_charts(scur, counts.read_csv(root / "data" / "entries.csv"), today) != scur
            rr_stale = rr_stale or sbo_stale or bl_stale or _vc_stale
        fd_stale = False
        if (root / "start" / "index.html").is_file():
            import front_door_score
            fd_stale = bool(front_door_score.refresh(root, today, dry=True)) or bool(front_door_wire.refresh(root, today, dry=True)) or not (root / "beats.html").is_file()
        extra_missing = not (root / "scoring-dates.ics").is_file() or not (root / "feed.xml").is_file() or not (root / "intake.html").is_file()
        chrome_stale = bool(site_chrome.apply_all_chrome(root, today, dry=True))
        if not existing and not letter_missing and not coming_stale and not q_stale and not rr_stale and not fd_stale and not extra_missing and not chrome_stale:
            quiet_written = []
            feed_written, _, _ = build_feeds.refresh(root, today, dry=dry)
            quiet_written.extend(feed_written)
            if refresh_sitemap(root, today, dry=dry):
                quiet_written.append("sitemap.xml")
            return live, quiet_written
    written = []
    for name in DOORWAY_PAGES:
        path = root / name
        if not path.is_file():
            raise SystemExit("stamp_doorway_pages: missing %s" % path)
        old = path.read_text(encoding="utf-8")
        new = stamp_page(name, old, live, built, update_id=update_id, root=root)
        if new != old:
            if not dry:
                path.write_text(new, encoding="utf-8")
            written.append(name)
    # Questions memory on questions.html (Barry go t5731u): refreshed on every stamp.
    qp = root / "questions.html"
    if qp.is_file():
        qold = qp.read_text(encoding="utf-8")
        qblock, _, _ = questions_memory.build(root, today, questions_memory.SHIP_LOG)
        qnew = questions_memory.apply(qold, qblock)
        if qnew != qold:
            if not dry:
                qp.write_text(qnew, encoding="utf-8")
            written.append("questions.html")
    # Front door score lines on start/index.html (Barry t5753u, 24 December 2026): rewritten on
    # every stamp from data/entries.csv as at the update date, so the front door never keeps an
    # earlier count date. Display only.
    if (root / "start" / "index.html").is_file():
        import front_door_score
        fd_changed = front_door_score.refresh(root, today, dry=dry)
        fw_changed = front_door_wire.refresh(root, today, dry=dry)
        if fd_changed or fw_changed:
            written.append("start/index.html")
    beats_changed, _ = beats_page.refresh(root, today, built=built, update_id=update_id, dry=dry)
    if beats_changed:
        written.append("beats.html")
    intake_changed, _ = build_intake.refresh(root, today, built=built, update_id=update_id, dry=dry)
    if intake_changed:
        written.append("intake.html")
    feed_written, _, _ = build_feeds.refresh(root, today, dry=dry)
    written.extend(feed_written)
    if refresh_sitemap(root, today, dry=dry):
        written.append("sitemap.xml")
    for rel in site_chrome.apply_all_chrome(root, today, dry=dry):
        if rel not in written:
            written.append(rel)
    _frows = counts.read_csv(root / "data" / "entries.csv")
    _fhtml, _fcsv, _fsum = failure_accountability.block(_frows, today, root)
    _fpath = root / "data" / "failure-modes.csv"
    _fold = _fpath.read_text(encoding="utf-8") if _fpath.is_file() else ""
    if _fold != _fcsv:
        if not dry:
            _fpath.write_text(_fcsv, encoding="utf-8")
        written.append("data/failure-modes.csv")
    _ip = root / "index.html"
    if _ip.is_file():
        _iold = _ip.read_text(encoding="utf-8")
        _inew = failure_accountability.apply_index(_iold, failure_accountability.index_line(_fsum))
        if _inew != _iold:
            if not dry:
                _ip.write_text(_inew, encoding="utf-8")
            written.append("index.html")
    return live, written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT), help="register tree (HTML at the root, data/entries.csv under it)")
    ap.add_argument("--today", help="count date YYYY-MM-DD (default: desk CST today)")
    ap.add_argument("--built", help="Built stamp, e.g. '2026-11-21 20:35 CST' (default: now CST)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="rewrite even when check_public_page_counts already PASSes")
    ap.add_argument("--update-id", default="", help="update letter, e.g. 2026-11-21l, written on every doorway page")
    a = ap.parse_args(argv)
    today = a.today or counts.desk_today()
    built = a.built or stamp_text()
    live, written = stamp_tree(Path(a.root), today, built, dry=a.dry_run, force=a.force, update_id=a.update_id)
    import earlier_evidence
    for name in earlier_evidence.refresh(Path(a.root), today, dry=a.dry_run):
        if name not in written:
            written.append(name)
    print("DOORWAY STAMP %s: %d rows, sha256 %s, built %s, as at %s%s"
          % ("DRY" if a.dry_run else "OK", live["total"], live["file_sha"], built, live["long"],
             "; rewrote " + ", ".join(written) if written else "; already current"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
# fix-pack-2026-12-29 (go t6251s30746)
