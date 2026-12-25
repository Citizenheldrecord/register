#!/usr/bin/env python3
"""Generate static scoring-dates.ics (RFC 5545) and feed.xml (RSS 2.0)
from data/entries.csv (Barry go t5840u, 24 December 2026; patched t5845u).
Display only: never writes data/entries.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
import xml.sax.saxutils as saxutils
from email.utils import format_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
sys.path.insert(0, str(ROOT / "scripts"))
import check_public_page_counts as counts  # noqa: E402
import regcore as rc  # noqa: E402
import reading_aids as ra  # noqa: E402

CST = dt.timezone(dt.timedelta(hours=-6), "CST")
REG_BASE = "https://register.sovereignrealism.ca/"
SCORED_DATE_RE = re.compile(r"SCORED\s+(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})", re.I)


def clean_plain(text: str, limit: int = 160) -> str:
    s = (text or "").strip()
    s = re.sub(r"^(?:PASS|FAILED)\s*:\s*", "", s, flags=re.I)
    s = s.replace("\u2014", " - ").replace("\u2013", " - ").replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = re.sub(r"\s+", " ", s).strip()
    # Cut before "FAILED:" clause if present for concise summary
    m = re.search(r"\s+FAILED\s*:", s)
    if m and m.start() > 25:
        s = s[:m.start()].rstrip(" .;,")
    if len(s) > limit:
        s = s[: limit - 3].rstrip(" ,;:") + "..."
    return s


def ics_escape(s: str) -> str:
    return (
        (s or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def ics_fold(line: str) -> str:
    # RFC 5545 75-octet folding
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out = []
    cur = ""
    limit = 75
    for ch in line:
        cand = cur + ch
        if len(cand.encode("utf-8")) > limit:
            out.append(cur)
            cur = " " + ch
            limit = 75
        else:
            cur = cand
    if cur:
        out.append(cur)
    return "\r\n".join(out)


def parse_scored_date(status_text: str, fallback: str, today: str) -> str:
    """Extract actual scored date from 'SCORED d Mon YYYY' in status_text."""
    m = SCORED_DATE_RE.search(status_text or "")
    if m:
        raw_d = re.sub(r"\s+", " ", m.group(1).strip())
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                return dt.datetime.strptime(raw_d, fmt).date().isoformat()
            except ValueError:
                pass
    if re.match(r"^\d{4}-\d{2}-\d{2}$", fallback or "") and fallback <= today:
        return fallback
    return today


def build_ics(rows, today: str) -> tuple[str, int]:
    c = rc.count_states(rows, today)
    byid = {r["id"]: r for r in rows}
    fx = ra.display_fixes(rows)
    cal_rows = []
    for rid, st in c["state"].items():
        if st not in ("Open", "Due"):
            continue
        r = byid[rid]
        sd = (r.get("sort_date") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", sd):
            continue
        if st == "Due" or sd >= today:
            cal_rows.append((st, r))
    cal_rows.sort(key=lambda item: (item[1]["sort_date"], item[1]["id"]))

    dtstamp = f"{today[:10].replace('-', '')}T180000Z"
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Sovereign Realism//Citizen Held Record Register//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Sovereign Realism Register Scoring Dates",
        "X-WR-CALDESC:Due and upcoming scoring dates from https://register.sovereignrealism.ca/",
    ]
    for st, r in cal_rows:
        rid = r["id"]
        d0 = dt.date.fromisoformat(r["sort_date"])
        d1 = d0 + dt.timedelta(days=1)
        owner = fx.get(rid, {}).get("owner", r.get("owner", ""))
        short_test = clean_plain(fx.get(rid, {}).get("test", r.get("test", "")), 120)
        url = f"{REG_BASE}#row-{rid}"
        uid_safe = re.sub(r"[^A-Za-z0-9._-]", "_", rid)
        prefix = "[DUE] " if st == "Due" else ""
        desc = f"State: {st} | Owner: {owner} | Section: {r.get('section', '')} | Test: {short_test} | URL: {url}"
        lines.extend([
            "BEGIN:VEVENT",
            f"UID:{uid_safe}@register.sovereignrealism.ca",
            f"DTSTAMP:{dtstamp}",
            f"DTSTART;VALUE=DATE:{d0.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{d1.strftime('%Y%m%d')}",
            f"SUMMARY:{ics_escape(f'{prefix}{rid}: {short_test}')}",
            f"DESCRIPTION:{ics_escape(desc)}",
            f"URL:{url}",
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    body = "\r\n".join(ics_fold(l) for l in lines) + "\r\n"
    return body, len(cal_rows)


def first_url(text: str) -> str:
    m = re.search(r"https?://[^\s;,)\"'<>]+", text or "")
    return m.group(0).rstrip(".,;)") if m else ""


def build_rss(rows, today: str, limit: int = 50) -> tuple[str, int]:
    c = rc.count_states(rows, today)
    byid = {r["id"]: r for r in rows}
    closers = rc.closed_by(rows)
    fx = ra.display_fixes(rows)

    verdicts = []
    for rid, st in c["state"].items():
        if st not in ("PASS", "FAILED"):
            continue
        sc = closers.get(rid)
        if isinstance(sc, str):
            sc_row = byid[sc]
        elif isinstance(sc, list):
            sc_row = sc[-1]
        elif isinstance(sc, dict):
            sc_row = sc
        else:
            sc_row = byid[rid]
        fallback_sd = (sc_row.get("sort_date") or byid[rid].get("sort_date") or today).strip()
        sd = parse_scored_date(sc_row.get("status", ""), fallback_sd, today)
        verdicts.append((sd, rid, st, byid[rid], sc_row))

    verdicts.sort(key=lambda x: (x[0], x[1]), reverse=True)
    verdicts = verdicts[:limit]

    d_today = dt.date.fromisoformat(today[:10])
    now_rfc = format_datetime(dt.datetime(d_today.year, d_today.month, d_today.day, 12, 0, 0, tzinfo=CST))
    items_xml = []
    for sd, rid, st, prow, srow in verdicts:
        d = dt.date.fromisoformat(sd)
        pub = format_datetime(dt.datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=CST))
        short_test = clean_plain(fx.get(rid, {}).get("test", prow.get("test", "")), 130)
        owner = clean_plain(fx.get(rid, {}).get("owner", prow.get("owner", "")), 120)
        status_txt = clean_plain(srow.get("status", st), 180)
        src = first_url(srow.get("measure", "") or prow.get("measure", ""))
        link = f"{REG_BASE}#row-{rid}"
        title = f"[{st}] {rid} - {short_test}"
        desc_parts = [
            f"Verdict: {status_txt}.",
            f"Owner: {owner}.",
            f"Test: {short_test}.",
        ]
        if src:
            desc_parts.append(f"Primary source: {src}")
        desc = " ".join(desc_parts)
        items_xml.append(
            "    <item>\n"
            f"      <title>{saxutils.escape(title)}</title>\n"
            f"      <link>{saxutils.escape(link)}</link>\n"
            f"      <guid isPermaLink=\"true\">{saxutils.escape(link)}</guid>\n"
            f"      <pubDate>{saxutils.escape(pub)}</pubDate>\n"
            f"      <description>{saxutils.escape(desc)}</description>\n"
            "    </item>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        "  <channel>\n"
        "    <title>Sovereign Realism Register - Scored Verdicts</title>\n"
        f"    <link>{REG_BASE}scored.html</link>\n"
        f'    <atom:link href="{REG_BASE}feed.xml" rel="self" type="application/rss+xml" />\n'
        "    <description>Latest PASS and FAILED verdicts scored against the official record by the Citizen Held Record register.</description>\n"
        "    <language>en-ca</language>\n"
        f"    <lastBuildDate>{saxutils.escape(now_rfc)}</lastBuildDate>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )
    return xml, len(verdicts)


def refresh(root: Path, today: str, dry: bool = False):
    rows = counts.read_csv(root / "data" / "entries.csv")
    ics_text, n_ics = build_ics(rows, today)
    rss_text, n_rss = build_rss(rows, today)
    written = []
    for fname, content in (("scoring-dates.ics", ics_text), ("feed.xml", rss_text)):
        p = root / fname
        old = p.read_text(encoding="utf-8") if p.is_file() else None
        if old != content:
            if not dry:
                p.write_text(content, encoding="utf-8")
            written.append(fname)
    return written, n_ics, n_rss


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=counts.desk_today())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    written, n_ics, n_rss = refresh(Path(a.root), a.today[:10], dry=a.dry_run)
    print(f"FEEDS {'DRY' if a.dry_run else 'OK'}: scoring-dates.ics ({n_ics} events), feed.xml ({n_rss} verdicts); written={written}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
