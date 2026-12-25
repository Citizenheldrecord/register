#!/usr/bin/env python3
"""Generate intake.html: Source trawl, intake rule, verified monthly reject counts,
and the public challenge protocol + challenge log (Barry go t5840u & steer t5841u,
24 December 2026). Display only: never writes data/entries.csv.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESK = Path("/workspace/sovereign-realism")
sys.path.insert(0, str(DESK / "tools"))
sys.path.insert(0, str(ROOT / "scripts"))
import check_public_page_counts as counts  # noqa: E402
import regcore as rc  # noqa: E402

CST = dt.timezone(dt.timedelta(hours=-6), "CST")


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def format_window_label(month_prefix: str, observed_dates: list[str], today: str | None = None) -> str:
    """Build a plain-English window label dynamically from month_prefix and latest log date."""
    y_str, m_str = month_prefix.split("-")[:2]
    year, month = int(y_str), int(m_str)
    first_day = dt.date(year, month, 1)
    month_name = first_day.strftime("%B")

    cap_day = None
    if today:
        try:
            cap_day = dt.date.fromisoformat(today[:10])
        except ValueError:
            pass
    candidates = []
    for d_str in observed_dates:
        if d_str.startswith(month_prefix + "-"):
            try:
                d_val = dt.date.fromisoformat(d_str[:10])
                if cap_day is None or d_val <= cap_day:
                    candidates.append(d_val)
            except ValueError:
                pass
    if cap_day and today and today.startswith(month_prefix + "-"):
        candidates.append(cap_day)

    end_day = max(candidates) if candidates else first_day
    start_label = f"1 {month_name} {year}"
    end_label = f"{end_day.day} {month_name} {year}"
    if end_day == first_day:
        return start_label
    return f"{start_label} to {end_label}"


def compute_monthly_stats(month_prefix: str = "2026-12", today: str | None = None):
    """Compute real, verifiable intake, sweep, source-gate and discard counts from desk logs."""
    y_str, m_str = month_prefix.split("-")[:2]
    first_day = dt.date(int(y_str), int(m_str), 1)
    short_m = first_day.strftime("%b")
    full_m = first_day.strftime("%B")
    year_s = str(first_day.year)
    observed_dates: list[str] = []

    intake_files = sorted(glob.glob(str(DESK / "reports" / f"INTAKE-{month_prefix}-*.md")))
    n_intake_sweeps = len(intake_files)
    for fp in intake_files:
        m_d = re.search(rf"({re.escape(month_prefix)}-\d{{2}})", Path(fp).name)
        if m_d:
            observed_dates.append(m_d.group(1))

    npl_path = DESK / "NEWS_PATTERN_LOG.md"
    n_wire_sweeps = 0
    if npl_path.is_file():
        npl_txt = npl_path.read_text(encoding="utf-8")
        n_wire_sweeps = len(re.findall(
            rf"(?m)^## .*?(?:{re.escape(month_prefix)}-|{re.escape(short_m)} {year_s}|{re.escape(full_m)} {year_s}).*", npl_txt
        ))
        for m_d in re.finditer(rf"(?m)^## .*?({re.escape(month_prefix)}-\d{{2}})", npl_txt):
            observed_dates.append(m_d.group(1))

    sgl_path = DESK / "SOURCE-GATE-LOG.md"
    nights = checked = passed = blocked = add_blocks = add_cleared = 0
    if sgl_path.is_file():
        for line in sgl_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s.startswith(f"- {month_prefix}-"):
                continue
            m_d = re.match(rf"^- ({re.escape(month_prefix)}-\d{{2}})", s)
            if m_d:
                observed_dates.append(m_d.group(1))
            m = re.search(r"checked (\d+), passed (\d+), blocked (\d+)", s)
            if m:
                nights += 1
                checked += int(m.group(1))
                passed += int(m.group(2))
                blocked += int(m.group(3))
            if "no row added" in s.lower():
                add_blocks += 1
            if "add step (primary-opened rule)" in s.lower() and "| cleared:" in s.lower():
                add_cleared += 1

    cand_path = DESK / "reports" / "CANDIDATES.md"
    entered_ids = set()
    dropped_map = {}  # id -> reason bucket
    held_ids = set()
    if cand_path.is_file():
        for line in cand_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not re.match(rf"^- {re.escape(month_prefix)}-", s):
                continue
            m_d = re.match(rf"^- ({re.escape(month_prefix)}-\d{{2}})", s)
            if m_d:
                observed_dates.append(m_d.group(1))
            m_id = re.search(r"CST\s+(?:ENTERED\s+)?([A-Z0-9][A-Z0-9/_-]{2,})", s)
            cid = m_id.group(1) if m_id else ""
            if "DROPPED" in s and cid:
                low = s.lower()
                if any(k in low for k in ("duplicate", "already published", "already tracked", "superseded", "replaced", "same", "late watch", "already live")):
                    reason = "Duplicate, already tracked or superseded"
                elif any(k in low for k in ("without a pass/failed", "data reading", "no binary", "threshold")):
                    reason = "No binary PASS/FAILED threshold"
                elif any(k in low for k in ("do not mention", "adjourned", "does not support", "primary")):
                    reason = "Primary source did not support claimed date or commitment"
                else:
                    reason = "Duplicate, already tracked or superseded"
                dropped_map.setdefault(cid, reason)
            elif "ENTERED" in s and "DROPPED" not in s and cid:
                entered_ids.add(cid)
            elif "HELD" in s and "DROPPED" not in s and "ENTERED" not in s and cid:
                held_ids.add(cid)

    reason_counts = {
        "Duplicate, already tracked or superseded": 0,
        "Primary source did not support claimed date or commitment": 0,
        "No binary PASS/FAILED threshold": 0,
        "Press chatter or opinion without official primary": 0,
    }
    for r in dropped_map.values():
        reason_counts[r] = reason_counts.get(r, 0) + 1

    return {
        "window_label": format_window_label(month_prefix, observed_dates, today=today),
        "intake_sweeps": n_intake_sweeps,
        "wire_sweeps": n_wire_sweeps,
        "sgl_nights": nights,
        "sgl_checked": checked,
        "sgl_passed": passed,
        "sgl_blocked": blocked,
        "add_blocks": add_blocks,
        "add_cleared": add_cleared,
        "entered": len(entered_ids),
        "dropped": len(dropped_map),
        "held": len(held_ids),
        "reasons": reason_counts,
    }


def render_html(root: Path, today: str, built: str, update_id: str) -> str:
    ent = root / "data" / "entries.csv"
    raw = ent.read_bytes()
    rows = counts.read_csv(ent)
    live = counts.live_counts(rows, today)
    sha = hashlib.sha256(raw).hexdigest()
    st = live["state"]
    long_date = live["long"]
    stats = compute_monthly_stats(today[:7], today=today)

    upd_str = f"update {update_id}, " if update_id else ""

    reason_rows = "".join(
        f"<tr><td>{esc(k)}</td><td class=\"num\">{v}</td></tr>"
        for k, v in stats["reasons"].items()
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="canonical" href="https://register.sovereignrealism.ca/intake.html">
<link rel="alternate" type="application/rss+xml" title="Sovereign Realism Register Verdicts (RSS)" href="https://register.sovereignrealism.ca/feed.xml">
<title>Intake, rejects and challenges | Citizen Held Record</title>
<link rel="stylesheet" href="assets/chr.css">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<script>
(function(){{try{{var m=localStorage.getItem("chr-theme")||"auto";
var d=m==="dark"||(m!=="light"&&window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches);
document.documentElement.setAttribute("data-theme", d?"dark":"light");}}catch(e){{}}}})();
</script>
</head>
<body class="page-shell" data-page="static">
<div class="top-stack">
<div class="maple-bar" aria-hidden="true"></div>
<header class="site-header">
  <div class="bar">
    <a class="brand" href="index.html">
      <span class="brand-kicker">Citizen Held Record</span>
      <span class="brand-name">The Register</span>
    </a>
    <nav class="pages" aria-label="Pages">
      <ol>
        <li><a href="what.html">What this is</a></li><li><a href="how.html">How it works</a></li><li><a href="coming-up.html">What's coming up</a></li><li><a href="scored.html">What's been scored</a></li><li><a href="beats.html">Beats</a></li><li><a href="simple-view/index.html">Simple view</a></li><li><a href="index.html">The register</a></li><li><a href="method.html">Method</a></li><li><a href="intake.html" aria-current="page">Intake</a></li><li><a href="plain-english.html">Plain English</a></li>
      </ol>
    </nav>
    <div class="header-actions">
      <a class="btn btn-primary suggest-nav" href="index.html#suggest-row">Suggest a row</a>
      <button type="button" class="theme-toggle" id="theme-toggle" aria-label="Switch colour theme">Theme: auto</button>
    </div>
  </div>
</header>
</div>

<main class="page essay">
<h1>Source trawl, intake rule and public challenges</h1>
<p class="lead">This register is fed by a scheduled daily sweep of official primary sources, not selective clipping. This page lists every source swept, the exact rule that admits or rejects a promise, verified monthly reject counts from the desk logs, and how anyone can challenge a scored verdict.</p>
<p class="small">Built {esc(built)} ({esc(upd_str)}as at {esc(long_date)}) from <a href="data/entries.csv">data/entries.csv</a> ({live['total']} entries: {live['promises']} promises, {st['PASS']} passed, {st['FAILED']} failed, {st['Open']} open, {st['Due']} past date; SHA-256 <code>{sha}</code>).</p>

<section id="intake-rule" class="panel">
<h2>1. Intake qualification rule</h2>
<p>A candidate enters the register only when all five requirements are met from an official primary source opened and archived by the desk:</p>
<ol>
  <li><b>Holder's own words:</b> the commitment as the government, official body or company wrote or spoke it.</li>
  <li><b>Official primary source:</b> a statute, Gazette notice, Order in Council, court docket, parliamentary record, ministerial release, regulator filing or official feed. Press coverage alone is treated as a lead only and never enters the register without its primary source.</li>
  <li><b>Named owner:</b> the minister, department, court, regulator or company answerable for delivery.</li>
  <li><b>Binary delivery test:</b> a plain-English PASS or FAILED condition written before the result is known.</li>
  <li><b>Dated scoring clock:</b> an outside deadline where the source gives one, or a clearly labelled register benchmark date where the promise left the clock open.</li>
</ol>
<p><b>What gets rejected:</b> leads with no official primary source, vague pledges with no checkable binary outcome, data readings without a pass/fail threshold, press chatter or opinion pieces, and duplicates of rows already tracked on the register.</p>
</section>

<section id="sources-swept" class="panel">
<h2>2. Primary sources swept and cadence</h2>
<p>The desk runs four scheduled passes every day (CST): the morning source run (about 07:30 to 07:45 CST), the evening wire (about 18:02 CST), the late pledge sweep (about 21:02 CST), and the nightly source-gate audit (about 23:45 to 00:05 CST).</p>
<div class="table-wrap"><table>
<thead><tr><th>Source group</th><th>Primary feeds swept</th><th>Cadence</th></tr></thead>
<tbody>
  <tr><td>Federal executive and news</td><td>Prime Minister's Office RSS (pm.gc.ca), canada.ca official news API, Orders in Council, Major Projects Office national projects registry</td><td>Three times daily (morning, evening, late)</td></tr>
  <tr><td>Statutes, Gazette and Parliament</td><td>Canada Gazette Parts I and II (regular and Extra issues), Justice Laws consolidated statutes, House of Commons and Senate Journals, LEGISinfo</td><td>Daily morning run and Gazette issue days</td></tr>
  <tr><td>Finance, trade, customs and regulators</td><td>Department of Finance Canada, CBSA Customs Notices, Global Affairs trade agreements index and EICS China EV quota reports, OSFI, Statistics Canada The Daily, Parliamentary Budget Officer (PBO), IAAC, CER, CNSC</td><td>Daily morning run</td></tr>
  <tr><td>Courts and provincial primaries</td><td>Supreme Court of Canada and Federal Court dockets, BC Gov News and Elections BC, Alberta Newsroom, Quebec official news, Ontario Newsroom RSS</td><td>Daily morning run</td></tr>
  <tr><td>International primary sources</td><td>European Commission, European Council and ECB; White House, USTR and US Congress; GOV.UK; China MFA, MOFCOM and gov.cn; IAEA, NATO and WTO</td><td>Daily morning run and evening wire</td></tr>
</tbody>
</table></div>
</section>

<section id="reject-counts" class="panel">
<h2>3. Verified intake and reject counts ({esc(stats['window_label'])})</h2>
<p>Every count below is computed directly from the desk's dated logs for {esc(stats['window_label'])} (<code>reports/INTAKE-{esc(today[:7])}-*.md</code>, <code>NEWS_PATTERN_LOG.md</code>, <code>SOURCE-GATE-LOG.md</code> and <code>reports/CANDIDATES.md</code>). Nothing is estimated.</p>
<div class="table-wrap"><table>
<thead><tr><th>Log metric ({esc(stats['window_label'])})</th><th class="num">Count</th></tr></thead>
<tbody>
  <tr><td>Daily morning primary-source intake sweeps filed</td><td class="num">{stats['intake_sweeps']}</td></tr>
  <tr><td>Total scheduled source and wire sweeps logged</td><td class="num">{stats['wire_sweeps']}</td></tr>
  <tr><td>Nightly source-gate audits completed</td><td class="num">{stats['sgl_nights']}</td></tr>
  <tr><td>Nightly source-gate checks: passed / blocked (total checked: {stats['sgl_checked']})</td><td class="num">{stats['sgl_passed']} passed / {stats['sgl_blocked']} blocked</td></tr>
  <tr><td>Entry-step refusals for missing official primary or archive record (cleared after archiving: {stats['add_cleared']})</td><td class="num">{stats['add_blocks']}</td></tr>
  <tr><td>Screened candidates entered into data/entries.csv</td><td class="num">{stats['entered']}</td></tr>
  <tr><td>Screened candidates dropped (rejected)</td><td class="num">{stats['dropped']}</td></tr>
  <tr><td>Screened candidates held pending an official date</td><td class="num">{stats['held']}</td></tr>
</tbody>
</table></div>

<h3>Dropped candidates by reason ({esc(stats['window_label'])})</h3>
<div class="table-wrap"><table>
<thead><tr><th>Rejection reason</th><th class="num">Dropped</th></tr></thead>
<tbody>
  {reason_rows}
  <tr class="total-row"><td><b>Total distinct candidates dropped</b></td><td class="num"><b>{stats['dropped']}</b></td></tr>
</tbody>
</table></div>
</section>

<section id="challenge-row" class="panel">
<h2>4. Challenge a scored row</h2>
<p>Any reader, journalist, official or organisation can challenge a PASS or FAILED verdict on this register.</p>
<ul>
  <li><b>How to submit a challenge:</b> email <a href="mailto:sovereignrealism.register@gmail.com?subject=Register%20challenge">sovereignrealism.register@gmail.com</a> with subject <code>Register challenge: &lt;ROW-ID&gt;</code>, naming the exact row ID and linking or attaching the official primary source that contradicts the scored reading.</li>
  <li><b>What evidence reopens a row:</b> only an official primary source dated on or before the row's scoring date showing that the factual reading was wrong (for example, a Gazette notice, court docket entry, statute or ministerial release that existed on the scoring date and was missed). Excuses, later extensions, re-announcements or press commentary never reopen a scored row.</li>
  <li><b>How corrections are recorded:</b> the register is append-only. If a challenge succeeds, a new superseding scoring entry is added pointing to the primary source and the earlier entry remains in the record.</li>
</ul>

<h3>Public challenge log</h3>
<div class="table-wrap"><table>
<thead><tr><th>Date received</th><th>Row ID</th><th>Ruling</th><th>Reason</th></tr></thead>
<tbody>
  <tr><td colspan="4">0 challenges received as at {esc(long_date)}. Every challenge received from this date forward is logged here with its ruling and primary-source reason.</td></tr>
</tbody>
</table></div>
</section>

<p class="small">Subscribe: <a href="scoring-dates.ics">Scoring calendar (.ics)</a> · <a href="feed.xml">RSS feed of verdicts (feed.xml)</a> · <a href="method.html">Full method and glossary</a> · <a href="index.html">Back to the register</a></p>
</main>

<!-- COPYRIGHT --><footer class="copyright"><p>&copy; 2026 Barry Sharp, Sovereign Realism. Citizen Held Record register.</p></footer><!-- /COPYRIGHT -->
</body>
</html>
"""


def refresh(root: Path, today: str, built: str = "", update_id: str = "", dry: bool = False):
    built = built or dt.datetime.now(CST).strftime("%Y-%m-%d %H:%M CST")
    html_text = render_html(root, today, built, update_id)
    out = root / "intake.html"
    old = out.read_text(encoding="utf-8") if out.is_file() else None
    changed = html_text != old
    if changed and not dry:
        out.write_text(html_text, encoding="utf-8")
    return changed, compute_monthly_stats(today[:7], today=today)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=counts.desk_today())
    ap.add_argument("--built", default="")
    ap.add_argument("--update-id", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    ch, stats = refresh(Path(a.root), a.today[:10], built=a.built, update_id=a.update_id, dry=a.dry_run)
    print(f"INTAKE {'DRY' if a.dry_run else 'OK'}: changed={ch}, stats={stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
