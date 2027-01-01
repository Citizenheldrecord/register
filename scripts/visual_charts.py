#!/usr/bin/env python3
"""Data-driven visual components for the Citizen Held Record public register.

Generates deterministic, accessible HTML and inline SVG visuals straight from
data/entries.csv with zero external dependencies:
  - KPI strip and proportional PASS / FAILED / Open / Past-due score bar
    (start/index.html and index.html, with Desk-set vs Outside-source split on index.html)
  - Failure anatomy (blocking layer) and Score by owner inline SVG charts (scored.html)
  - Upcoming scoring-wave monthly column inline SVG chart (coming-up.html)

Display only: never writes data/entries.csv.
House style: plain English, straight quotes, no em or en dashes, "per cent" (never "%"
in visible text), dates like "24 December 2026", never the banned word "ledger".
"""
from pathlib import Path
import collections
import datetime as dt
import html as html_lib
import math
import re

import blocking_layer
import reading_aids as ra
import regcore as rc
import score_by_owner
import failure_accountability

KPI_START = "<!-- ED-VISUAL-KPI -->"
KPI_END = "<!-- /ED-VISUAL-KPI -->"
SCORED_START = "<!-- ED-VISUAL-SCORED-CHARTS -->"
SCORED_END = "<!-- /ED-VISUAL-SCORED-CHARTS -->"
TIMELINE_START = "<!-- ED-VISUAL-TIMELINE -->"
TIMELINE_END = "<!-- /ED-VISUAL-TIMELINE -->"

MONTH_SHORT = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}


def _esc(s):
    return html_lib.escape(str(s), quote=True)


def _nice_ticks(max_val, target_steps=4):
    """Return clean integer ticks [0, step, ...] covering max_val."""
    if max_val <= 0:
        return [0, 5], 5
    raw_step = max_val / float(target_steps)
    for step in (1, 2, 5, 10, 15, 20, 25, 30, 50, 100):
        if step >= raw_step:
            top = int(math.ceil(max_val / float(step)) * step)
            ticks = list(range(0, top + 1, step))
            return ticks, top
    step = int(math.ceil(raw_step / 50.0) * 50)
    top = int(math.ceil(max_val / float(step)) * step)
    return list(range(0, top + 1, step)), top


def _upsert_block(text, start_mark, end_mark, block, anchor_re, insert_after=True):
    """Idempotently replace a marked block or insert it relative to anchor_re."""
    pat = re.compile(re.escape(start_mark) + r".*?" + re.escape(end_mark), re.S)
    if pat.search(text):
        return pat.sub(lambda m: block, text, count=1)
    m = re.search(anchor_re, text, re.S)
    if not m:
        raise SystemExit(f"visual_charts: anchor not found for {start_mark}")
    if insert_after:
        return text[:m.end()] + "\n" + block + text[m.end():]
    return text[:m.start()] + block + "\n" + text[m.start():]


def _ensure_kicker(text, h1_needle, kicker_text):
    """Insert an editorial kicker paragraph directly above h1_needle if absent."""
    kicker_html = f'<p class="ed-kicker">{_esc(kicker_text)}</p>'
    if kicker_html in text:
        return text
    if h1_needle not in text:
        return text
    return text.replace(h1_needle, kicker_html + "\n" + h1_needle, 1)


SECTION_ORDER = [
    ("CANADA", "Canada"),
    ("WATCH", "Watch"),
    ("DESK", "Desk"),
    ("RECORDED", "Recorded"),
]


def section_breakdown(rows, iso, csv_href="data/entries.csv"):
    """Compact passed and failed counts for each register section (Barry go t5882u, 25 December 2026).

    Uses the same promise states as the headline score (rc.count_states), so the four
    sections add up to the headline passed and failed counts. Computed from the rows,
    never hardcoded. Stops the build if a section is not listed or the sums differ.
    """
    c = rc.count_states(rows, iso)
    state = c["state"]
    byid = {r["id"]: r for r in rows}
    tab = collections.defaultdict(collections.Counter)
    for rid, st in state.items():
        tab[(byid[rid].get("section") or "").strip()][st] += 1
    unknown = sorted(set(tab) - {s for s, _ in SECTION_ORDER})
    if unknown:
        raise SystemExit("visual_charts: section values not listed: %s" % ", ".join(unknown))
    n_pass = sum(1 for v in state.values() if v == "PASS")
    n_fail = sum(1 for v in state.values() if v == "FAILED")
    items = []
    sum_p = sum_f = 0
    for sec, lab in SECTION_ORDER:
        p, f = tab[sec]["PASS"], tab[sec]["FAILED"]
        sum_p += p
        sum_f += f
        items.append(
            f'    <li><span class="ed-section-name">{_esc(lab)} ({sec})</span>'
            f'<span class="ed-section-counts"><span class="ed-section-pass">{p} passed</span>, '
            f'<span class="ed-section-fail">{f} failed</span> ({p + f} scored)</span></li>'
        )
    if (sum_p, sum_f) != (n_pass, n_fail):
        raise SystemExit("visual_charts: section counts %d passed, %d failed do not add up to the headline %d passed, %d failed"
                         % (sum_p, sum_f, n_pass, n_fail))
    return f"""<div class="ed-section-breakdown" id="scored-by-register-section">
  <div class="ed-section-head">
    <span class="ed-section-title">The {n_pass + n_fail} scored promises, split into the register's four sections</span>
    <span class="ed-section-total">{n_pass} passed, {n_fail} failed in all</span>
  </div>
  <ul class="ed-section-list">
""" + "\n".join(items) + f"""
  </ul>
  <p class="ed-section-note">Each promise appears once, in its section in <a href="{csv_href}">data/entries.csv</a>, with the same counting rule as the headline score.</p>
</div>"""


def kpi_and_score_bar(rows, iso, include_split=False):
    """Build the 5-card KPI strip and proportional status bar from rows."""
    c = rc.count_states(rows, iso)
    state = c["state"]
    byid = {r["id"]: r for r in rows}

    total_rows = len(rows)
    promises = len(state)
    n_pass = sum(1 for v in state.values() if v == "PASS")
    n_fail = sum(1 for v in state.values() if v == "FAILED")
    n_open = sum(1 for v in state.values() if v == "Open")
    n_due = sum(1 for v in state.values() if v == "Due")
    n_scored = n_pass + n_fail
    n_other = promises - (n_pass + n_fail + n_due + n_open)

    pass_rate = (100.0 * n_pass / n_scored) if n_scored else 0.0
    fail_rate = (100.0 * n_fail / n_scored) if n_scored else 0.0

    d0 = dt.date.fromisoformat(iso[:10])
    end30 = (d0 + dt.timedelta(days=30)).isoformat()
    next_30 = sum(
        1 for rid, st in state.items()
        if st == "Open" and iso[:10] <= (byid[rid].get("sort_date") or "") <= end30
    )

    due_ids = sorted(rid for rid, st in state.items() if st == "Due")
    if not due_ids:
        due_sub = "None past date"
    elif len(due_ids) <= 3:
        due_sub = ", ".join(due_ids)
    else:
        due_sub = f"{due_ids[0]}, {due_ids[1]} (+{len(due_ids) - 2} more)"

    denom = float(promises) if promises else 1.0
    p_pass = 100.0 * n_pass / denom
    p_fail = 100.0 * n_fail / denom
    p_due = 100.0 * n_due / denom
    p_open = 100.0 * n_open / denom
    p_oth = 100.0 * n_other / denom

    long_date = rc.long_date(iso[:10])
    section_html = section_breakdown(
        rows, iso, "data/entries.csv" if include_split else "https://register.sovereignrealism.ca/data/entries.csv")

    accountability_html = ""
    if include_split:
        _fh, _fc, _fs = failure_accountability.block(rows, iso[:10], Path(__file__).resolve().parents[1])
        accountability_html = chr(10) + failure_accountability.index_line(_fs).rstrip(chr(10))
    split_html = ""
    if include_split:
        split = {k: collections.Counter() for k in ("desk", "mixed", "outside")}
        for rid, st in state.items():
            split[ra.date_basis(byid[rid])][st] += 1
        desk_tot = sum(split["desk"].values())
        desk_p, desk_f, desk_o = split["desk"]["PASS"], split["desk"]["FAILED"], split["desk"]["Open"]
        desk_sc = desk_p + desk_f
        desk_rate = (100.0 * desk_p / desk_sc) if desk_sc else 0.0
        desk_pw = (100.0 * desk_p / desk_sc) if desk_sc else 0.0
        desk_fw = (100.0 * desk_f / desk_sc) if desk_sc else 0.0

        out_tot = sum(split["outside"].values()) + sum(split["mixed"].values())
        out_p = split["outside"]["PASS"] + split["mixed"]["PASS"]
        out_f = split["outside"]["FAILED"] + split["mixed"]["FAILED"]
        out_o = split["outside"]["Open"] + split["mixed"]["Open"]
        out_sc = out_p + out_f
        out_rate = (100.0 * out_p / out_sc) if out_sc else 0.0
        out_pw = (100.0 * out_p / out_sc) if out_sc else 0.0
        out_fw = (100.0 * out_f / out_sc) if out_sc else 0.0

        split_html = f"""
    <div class="ed-split-compare" aria-label="Pass rate by date source">
      <div>
        <div class="ed-split-item-head">
          <span>Desk-set benchmark dates ({desk_tot} promises)</span>
          <span class="ed-split-pct">{desk_rate:.1f} per cent pass rate</span>
        </div>
        <div class="ed-split-track" role="img" aria-label="Desk-set benchmark dates: {desk_p} passed, {desk_f} failed">
          <div class="ed-seg ed-seg-pass" style="width:{desk_pw:.2f}%"></div>
          <div class="ed-seg ed-seg-fail" style="width:{desk_fw:.2f}%"></div>
        </div>
        <div class="ed-split-meta">{desk_p} passed, {desk_f} failed ({desk_sc} scored), {desk_o} open</div>
      </div>
      <div>
        <div class="ed-split-item-head">
          <span>Outside-source dates ({out_tot} promises)</span>
          <span class="ed-split-pct">{out_rate:.1f} per cent pass rate</span>
        </div>
        <div class="ed-split-track" role="img" aria-label="Outside-source dates: {out_p} passed, {out_f} failed">
          <div class="ed-seg ed-seg-pass" style="width:{out_pw:.2f}%"></div>
          <div class="ed-seg ed-seg-fail" style="width:{out_fw:.2f}%"></div>
        </div>
        <div class="ed-split-meta">{out_p} passed, {out_f} failed ({out_sc} scored), {out_o} open</div>
      </div>
    </div>"""

    return f"""{KPI_START}
<section aria-label="Register score overview">
  <div class="ed-kpi-grid">
    <div class="ed-kpi">
      <span class="ed-kpi-label">Promises tracked</span>
      <span class="ed-kpi-val">{promises}</span>
      <span class="ed-kpi-sub">{total_rows} rows with scoring logs</span>
    </div>
    <div class="ed-kpi kpi-pass">
      <span class="ed-kpi-label">Passed</span>
      <span class="ed-kpi-val">{n_pass}</span>
      <span class="ed-kpi-sub">{pass_rate:.1f} per cent of {n_scored} scored</span>
    </div>
    <div class="ed-kpi kpi-fail">
      <span class="ed-kpi-label">Failed</span>
      <span class="ed-kpi-val">{n_fail}</span>
      <span class="ed-kpi-sub">{fail_rate:.1f} per cent of {n_scored} scored</span>
    </div>
    <div class="ed-kpi kpi-open">
      <span class="ed-kpi-label">Open on the clock</span>
      <span class="ed-kpi-val">{n_open}</span>
      <span class="ed-kpi-sub">{next_30} due in next 30 days</span>
    </div>
    <div class="ed-kpi kpi-due">
      <span class="ed-kpi-label">Past date, unscored</span>
      <span class="ed-kpi-val">{n_due}</span>
      <span class="ed-kpi-sub">{_esc(due_sub)}</span>
    </div>
  </div>
  <div class="ed-score-card">
    <div class="ed-score-head">
      <span class="ed-score-title">All {promises} promises by current status, as at {_esc(long_date)}</span>
      <span class="ed-score-rate">Scored pass rate: <strong>{pass_rate:.1f} per cent</strong> ({n_pass} of {n_scored})</span>
    </div>
    <div class="ed-bar-track" role="img" aria-label="Proportional status bar: {n_pass} passed, {n_fail} failed, {n_due} past due, {n_open} open, {n_other} recorded or other">
      <div class="ed-seg ed-seg-pass" style="width:{p_pass:.2f}%"></div>
      <div class="ed-seg ed-seg-fail" style="width:{p_fail:.2f}%"></div>
      <div class="ed-seg ed-seg-due" style="width:{p_due:.2f}%"></div>
      <div class="ed-seg ed-seg-open" style="width:{p_open:.2f}%"></div>
      <div class="ed-seg ed-seg-other" style="width:{p_oth:.2f}%"></div>
    </div>
    <ul class="ed-legend">
      <li><span class="ed-dot ed-dot-pass"></span>Passed: {n_pass}</li>
      <li><span class="ed-dot ed-dot-fail"></span>Failed: {n_fail}</li>
      <li><span class="ed-dot ed-dot-due"></span>Past date: {n_due}</li>
      <li><span class="ed-dot ed-dot-open"></span>Open: {n_open}</li>
      <li><span class="ed-dot ed-dot-other"></span>Recorded as fact or other: {n_other}</li>
    </ul>
  {section_html}{accountability_html}{split_html}
  </div>
</section>
{KPI_END}"""


def apply_front_door(text, rows, iso):
    """Apply kicker and KPI + score bar to start/index.html."""
    text = _ensure_kicker(text, "<h1>Sovereign Realism</h1>", "Citizen Held Record · Public Scoreboard")
    block = kpi_and_score_bar(rows, iso, include_split=False)
    anchor = r"<p>As at \d+ \w+ \d{4} the register holds \d+ promises\.[^<]*</p>"
    return _upsert_block(text, KPI_START, KPI_END, block, anchor, insert_after=True)


def apply_main_register(text, rows, iso):
    """Apply kicker and KPI + score bar + date-source split to index.html."""
    text = _ensure_kicker(text, "<h1>The Register</h1>", "Citizen Held Record · Full Public Record")
    block = kpi_and_score_bar(rows, iso, include_split=True)
    return _upsert_block(text, KPI_START, KPI_END, block, r"<!-- STATUS-SUMMARY -->", insert_after=False)


def _blocking_layer_svg(ordered_layers, total_failed):
    W = 920
    label_x = 290
    bar_x = 304
    bar_max_w = 455
    row_h = 34
    top_pad = 16
    bot_pad = 24
    H = top_pad + len(ordered_layers) * row_h + bot_pad
    max_val = max((v for _, v in ordered_layers), default=1)
    ticks, _ = _nice_ticks(max_val, target_steps=3)
    axis_max = max(max_val, 1)

    parts = [
        f'<svg class="ed-chart-svg" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Horizontal bar chart of {total_failed} failed promises by blocking layer">',
        '<style>text{font-family:"IBM Plex Sans",-apple-system,sans-serif;}</style>',
    ]
    for tick in ticks:
        if tick > axis_max:
            continue
        tx = bar_x + (tick / float(axis_max)) * bar_max_w
        parts.append(f'<line x1="{tx:.1f}" y1="{top_pad - 6}" x2="{tx:.1f}" y2="{H - bot_pad + 2}" stroke="#e4e2dc" stroke-width="1" />')
        parts.append(f'<text x="{tx:.1f}" y="{H - 6}" text-anchor="middle" font-size="11" fill="#646873">{tick}</text>')

    for idx, (label, val) in enumerate(ordered_layers):
        y = top_pad + idx * row_h
        cy = y + 17
        bw = (val / float(axis_max)) * bar_max_w
        share = (100.0 * val / total_failed) if total_failed else 0.0
        fill = "#a82424" if idx == 0 else ("#bd4b4b" if idx < 6 else "#d07676")
        fw = "600" if idx == 0 else "500"
        parts.append(f'<text x="{label_x}" y="{cy}" text-anchor="end" font-size="13" font-weight="{fw}" fill="#18181b">{_esc(label)}</text>')
        parts.append(f'<rect x="{bar_x}" y="{y + 4}" width="{bar_max_w}" height="18" rx="3" fill="#f3f1eb" />')
        parts.append(f'<rect x="{bar_x}" y="{y + 4}" width="{bw:.1f}" height="18" rx="3" fill="{fill}" />')
        parts.append(f'<text x="{bar_x + bar_max_w + 12}" y="{cy}" font-size="12.5" font-weight="600" fill="#18181b">{val} <tspan font-weight="400" fill="#646873">({share:.1f} per cent)</tspan></text>')

    parts.append("</svg>")
    return "\n".join(parts)


def _owner_score_svg(owner_rows):
    W = 920
    label_x = 290
    bar_x = 304
    bar_max_w = 435
    row_h = 30
    top_pad = 26
    bot_pad = 22
    H = top_pad + len(owner_rows) * row_h + bot_pad
    max_total = max((p + f for _, p, f in owner_rows), default=1)
    ticks, _ = _nice_ticks(max_total, target_steps=5)
    axis_max = max(max_total, 1)

    parts = [
        f'<svg class="ed-chart-svg" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Horizontal stacked bar chart of passed and failed promises by owner">',
        '<style>text{font-family:"IBM Plex Sans",-apple-system,sans-serif;}</style>',
        f'<rect x="{bar_x}" y="4" width="11" height="11" rx="2" fill="#1f6f4a" />',
        f'<text x="{bar_x + 16}" y="13.5" font-size="12" font-weight="500" fill="#155236">Passed</text>',
        f'<rect x="{bar_x + 76}" y="4" width="11" height="11" rx="2" fill="#a82424" />',
        f'<text x="{bar_x + 92}" y="13.5" font-size="12" font-weight="500" fill="#871a1a">Failed</text>',
    ]
    for tick in ticks:
        if tick > axis_max:
            continue
        tx = bar_x + (tick / float(axis_max)) * bar_max_w
        parts.append(f'<line x1="{tx:.1f}" y1="{top_pad - 2}" x2="{tx:.1f}" y2="{H - bot_pad + 2}" stroke="#e4e2dc" stroke-width="1" />')
        parts.append(f'<text x="{tx:.1f}" y="{H - 6}" text-anchor="middle" font-size="11" fill="#646873">{tick}</text>')

    for idx, (label, p_cnt, f_cnt) in enumerate(owner_rows):
        y = top_pad + idx * row_h
        cy = y + 16
        pw = (p_cnt / float(axis_max)) * bar_max_w
        fw = (f_cnt / float(axis_max)) * bar_max_w
        tot = p_cnt + f_cnt
        rate = f"{round(100.0 * p_cnt / tot)} per cent" if tot else "0 per cent"
        parts.append(f'<text x="{label_x}" y="{cy}" text-anchor="end" font-size="12.5" font-weight="500" fill="#18181b">{_esc(label)}</text>')
        parts.append(f'<rect x="{bar_x}" y="{y + 4}" width="{bar_max_w}" height="16" rx="3" fill="#f3f1eb" />')
        if p_cnt > 0:
            parts.append(f'<rect x="{bar_x}" y="{y + 4}" width="{pw:.1f}" height="16" rx="2" fill="#1f6f4a" />')
        if f_cnt > 0:
            fx = bar_x + pw + (1.5 if p_cnt > 0 else 0)
            parts.append(f'<rect x="{fx:.1f}" y="{y + 4}" width="{max(fw - (1.5 if p_cnt > 0 else 0), 2):.1f}" height="16" rx="2" fill="#a82424" />')
        parts.append(f'<text x="{bar_x + bar_max_w + 12}" y="{cy}" font-size="12" font-weight="600" fill="#18181b">{p_cnt}P / {f_cnt}F <tspan font-weight="400" fill="#646873">({rate})</tspan></text>')

    parts.append("</svg>")
    return "\n".join(parts)


def scored_charts(rows, iso):
    """Build blocking-layer and score-by-owner inline SVG chart cards for scored.html."""
    c = rc.count_states(rows, iso)
    state = c["state"]
    byid = {r["id"]: r for r in rows}
    closers = rc.closed_by(rows)

    # 1. Blocking layers across all FAILED promises
    failed_ids = [rid for rid, st in state.items() if st == "FAILED"]
    total_failed = len(failed_ids)
    total_passed = sum(1 for st in state.values() if st == "PASS")
    layer_counts = collections.Counter()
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
        raw = blocking_layer.extract_layer(sc_row.get("status", ""))
        layer_counts[blocking_layer.classify(raw)] += 1
    ordered_layers = sorted(layer_counts.items(), key=lambda kv: (-kv[1], kv[0]))

    top_layer_name, top_layer_val = ordered_layers[0] if ordered_layers else ("None", 0)
    top_layer_share = (100.0 * top_layer_val / total_failed) if total_failed else 0.0

    # 2. Score by owner (owners with >= 4 scored pass/fail promises)
    owner_tab = collections.defaultdict(collections.Counter)
    for rid, st in state.items():
        if st in ("PASS", "FAILED"):
            grp = score_by_owner.classify_owner(byid[rid].get("owner", ""))
            owner_tab[grp][st] += 1
    all_owners = [
        (grp, cnt["PASS"], cnt["FAILED"])
        for grp, cnt in owner_tab.items()
        if (cnt["PASS"] + cnt["FAILED"]) >= 4
    ]
    all_owners.sort(key=lambda x: (-(x[1] + x[2]), -x[1], x[0]))
    if len(all_owners) < 4:
        all_owners = sorted(
            [(grp, cnt["PASS"], cnt["FAILED"]) for grp, cnt in owner_tab.items()],
            key=lambda x: (-(x[1] + x[2]), -x[1], x[0]),
        )[:12]

    long_date = rc.long_date(iso[:10])
    section_html = section_breakdown(rows, iso)
    return f"""{SCORED_START}
{section_html}
<section class="ed-charts-grid" aria-label="Visual breakdown of scored promises">
  <div class="ed-chart-card">
    <p class="ed-chart-kicker">Failure Anatomy · {total_failed} Failed Promises</p>
    <h2 class="ed-chart-title">Where failed promises stuck (blocking layer)</h2>
    <p class="ed-chart-sub">Every failed promise records the structural layer where delivery stopped. {_esc(top_layer_name)} is the largest single blocker ({top_layer_val} of {total_failed}, or {top_layer_share:.1f} per cent).</p>
    {_blocking_layer_svg(ordered_layers, total_failed)}
    <p class="ed-chart-foot">Source: data/entries.csv ({total_failed} failed promises across {len(ordered_layers)} blocking layers), as at {_esc(long_date)}. Full table below.</p>
  </div>
  <div class="ed-chart-card">
    <p class="ed-chart-kicker">Accountability · Top Scored Owners</p>
    <h2 class="ed-chart-title">Score by owner (passed versus failed)</h2>
    <p class="ed-chart-sub">Owners with at least four scored pass/fail promises, ordered by total scored volume. Pass rates are calculated on scored pass/fail promises only.</p>
    {_owner_score_svg(all_owners)}
    <p class="ed-chart-foot">Source: data/entries.csv ({total_passed} passed, {total_failed} failed across all owners), as at {_esc(long_date)}. Owners with fewer than four scored rows appear in the full table below.</p>
  </div>
</section>
{SCORED_END}"""


def apply_scored_charts(text, rows, iso):
    """Apply kicker and scored SVG charts to scored.html."""
    text = _ensure_kicker(text, "<h1>What&#x27;s been scored</h1>", "Citizen Held Record · Verdict Breakdown")
    block = scored_charts(rows, iso)
    anchor = r'<p class="small">Subscribe:.*?</p>'
    return _upsert_block(text, SCORED_START, SCORED_END, block, anchor, insert_after=True)


def coming_up_timeline(rows, iso):
    """Build the monthly scoring-wave column chart for coming-up.html from data/entries.csv."""
    today = iso[:10]
    d0 = dt.date.fromisoformat(today)
    c = rc.count_states(rows, today)
    state = c["state"]
    byid = {r["id"]: r for r in rows}

    # Same live classification as build_feeds.py and test_pipeline.sh Test 23
    live_rows = []
    n_open = 0
    n_due = 0
    for rid, st in state.items():
        if st not in ("Open", "Due"):
            continue
        sd = (byid[rid].get("sort_date") or "").strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", sd):
            continue
        if st == "Due" or sd >= today:
            live_rows.append((st, sd))
            if st == "Due":
                n_due += 1
            else:
                n_open += 1

    # Rolling 13-month window starting at current month, plus Past due, next full year, and beyond
    month_keys = []
    y, m = d0.year, d0.month
    for _ in range(13):
        month_keys.append((y, m))
        m += 1
        if m == 13:
            m = 1
            y += 1
    last_win_y, last_win_m = month_keys[-1]
    # The first later column takes whatever is left of the year the window ends in (Barry go t6094u),
    # so months after the window are never counted under a later year.
    next_single_y = last_win_y + 1 if last_win_m == 12 else last_win_y

    buckets = [("Past due", "due", 0)]
    ym_to_idx = {}
    for i, (by, bm) in enumerate(month_keys):
        label = f"{MONTH_SHORT[bm]} {str(by)[2:]}"
        kind = "cliff" if i == 0 else "normal"
        ym_to_idx[(by, bm)] = len(buckets)
        buckets.append([label, kind, 0])
    # Convert first element to list for mutability
    buckets[0] = ["Past due", "due", 0]
    idx_next_y = len(buckets)
    buckets.append([str(next_single_y), "later", 0])
    idx_beyond = len(buckets)
    buckets.append([f"{next_single_y + 1}+", "later", 0])

    import calendar
    cur_month_end_day = calendar.monthrange(d0.year, d0.month)[1]
    cur_month_end_iso = f"{d0.year:04d}-{d0.month:02d}-{cur_month_end_day:02d}"
    cur_month_end_count = 0

    for st, sd in live_rows:
        if st == "Due" or sd < today:
            buckets[0][2] += 1
            continue
        sy, sm = int(sd[:4]), int(sd[5:7])
        if (sy, sm) in ym_to_idx:
            buckets[ym_to_idx[(sy, sm)]][2] += 1
            if sd == cur_month_end_iso:
                cur_month_end_count += 1
        elif sy == next_single_y:
            buckets[idx_next_y][2] += 1
        else:
            buckets[idx_beyond][2] += 1

    # Mark major future monthly peaks (>= 40 rows) inside the 12 future months
    peak_labels = []
    for i in range(2, 14):
        if buckets[i][2] >= 40:
            buckets[i][1] = "peak"
            peak_labels.append(buckets[i][0].split()[0])

    total_live = sum(b[2] for b in buckets)
    max_val = max((b[2] for b in buckets), default=1)
    ticks, max_y = _nice_ticks(max_val, target_steps=4)
    if max_y < 15:
        ticks, max_y = [0, 5, 10, 15], 15

    W = 920
    H = 290
    pad_l = 42
    pad_r = 18
    pad_t = 44
    pad_b = 46
    chart_w = W - pad_l - pad_r
    chart_h = H - pad_t - pad_b
    n = len(buckets)
    slot_w = chart_w / float(n)
    bar_w = slot_w * 0.64

    colors = {
        "due": "#b45309",
        "cliff": "#a82424",
        "peak": "#142842",
        "normal": "#335c81",
        "later": "#7c8594",
    }

    _MONTH_FULL = ("", "January", "February", "March", "April", "May", "June",
                   "July", "August", "September", "October", "November", "December")
    cur_label = f"{_MONTH_FULL[d0.month]} {d0.year}"
    cur_count = buckets[1][2]
    cur_end_label = f"{cur_month_end_day} {MONTH_SHORT[d0.month]}"
    cur_legend = (
        f"{cur_label} wave ({cur_count}, with {cur_month_end_count} on {cur_end_label})"
        if cur_month_end_count >= 5
        else f"{cur_label} wave ({cur_count})"
    )
    peak_legend = (
        f"Peak cliffs ({', '.join(peak_labels)})"
        if peak_labels
        else "Peak monthly clusters"
    )

    parts = [
        f'<svg class="ed-chart-svg" viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Column chart of {total_live} upcoming promises grouped by scoring month">',
        '<style>text{font-family:"IBM Plex Sans",-apple-system,sans-serif;}</style>',
        f'<rect x="{pad_l}" y="6" width="10" height="10" rx="2" fill="#b45309" />',
        f'<text x="{pad_l + 15}" y="15" font-size="11.5" fill="#3f3f46">Past due ({buckets[0][2]})</text>',
        f'<rect x="{pad_l + 96}" y="6" width="10" height="10" rx="2" fill="#a82424" />',
        f'<text x="{pad_l + 111}" y="15" font-size="11.5" fill="#3f3f46">{_esc(cur_legend)}</text>',
        f'<rect x="{pad_l + 388}" y="6" width="10" height="10" rx="2" fill="#142842" />',
        f'<text x="{pad_l + 403}" y="15" font-size="11.5" fill="#3f3f46">{_esc(peak_legend)}</text>',
        f'<rect x="{pad_l + 558}" y="6" width="10" height="10" rx="2" fill="#335c81" />',
        f'<text x="{pad_l + 573}" y="15" font-size="11.5" fill="#3f3f46">Scheduled next 12m</text>',
        f'<rect x="{pad_l + 706}" y="6" width="10" height="10" rx="2" fill="#7c8594" />',
        f'<text x="{pad_l + 721}" y="15" font-size="11.5" fill="#3f3f46">{next_single_y} and beyond</text>',
    ]

    for tick in ticks:
        ty = pad_t + chart_h - (tick / float(max_y)) * chart_h
        stroke = "#cfcac0" if tick == 0 else "#e8e5de"
        parts.append(f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{W - pad_r}" y2="{ty:.1f}" stroke="{stroke}" stroke-width="1" />')
        parts.append(f'<text x="{pad_l - 8}" y="{ty + 4:.1f}" text-anchor="end" font-size="11" fill="#646873">{tick}</text>')

    for i, (label, kind, val) in enumerate(buckets):
        cx = pad_l + i * slot_w + slot_w / 2.0
        bx = cx - bar_w / 2.0
        bh = max((val / float(max_y)) * chart_h, 3.0) if val > 0 else 0.0
        by = pad_t + chart_h - bh
        fill = colors[kind]
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="3" fill="{fill}" />')
        fw_val = "700" if kind in ("cliff", "peak") else "600"
        col_val = "#871a1a" if kind == "cliff" else "#18181b"
        parts.append(f'<text x="{cx:.1f}" y="{by - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="{fw_val}" fill="{col_val}">{val}</text>')
        fw_lab = "700" if kind in ("cliff", "due") else "500"
        col_lab = "#871a1a" if kind == "cliff" else "#3f3f46"
        parts.append(f'<text x="{cx:.1f}" y="{pad_t + chart_h + 18}" text-anchor="middle" font-size="11" font-weight="{fw_lab}" fill="{col_lab}">{_esc(label)}</text>')

    if cur_month_end_count >= 5:
        cur_cx = pad_l + 1 * slot_w + slot_w / 2.0
        parts.append(f'<text x="{cur_cx:.1f}" y="{pad_t + chart_h + 33}" text-anchor="middle" font-size="10" font-weight="600" fill="#a82424">({cur_month_end_count} on {_esc(cur_end_label)})</text>')

    parts.append("</svg>")
    svg = "\n".join(parts)

    # Dynamic subtitle highlighting the top upcoming clusters
    top_months = sorted(
        [(buckets[i][0], buckets[i][2]) for i in range(1, 14) if buckets[i][2] > 0],
        key=lambda x: (-x[1], x[0]),
    )[:3]
    cluster_txt = ", ".join(f"{lab} ({cnt} rows)" for lab, cnt in top_months)
    long_date = rc.long_date(today)

    return f"""{TIMELINE_START}
<section class="ed-chart-card" style="margin: 18px 0 24px;" aria-label="Upcoming scoring waves by month">
  <p class="ed-chart-kicker">Scoring Calendar · {total_live} Live Promises</p>
  <h2 class="ed-chart-title">When the scoring waves land</h2>
  <p class="ed-chart-sub">All {n_open} open promises and {n_due} past-due rows grouped by scoring month. Largest monthly clusters in the next year: {_esc(cluster_txt)}.</p>
  {svg}
  <p class="ed-chart-foot">Source: scoring-dates.ics / data/entries.csv ({total_live} live promises: {n_open} open and {n_due} past date), as at {_esc(long_date)}.</p>
</section>
{TIMELINE_END}"""


def apply_coming_up_timeline(text, rows, iso):
    """Apply kicker and monthly scoring-wave timeline chart to coming-up.html."""
    text = _ensure_kicker(text, "<h1>What&#x27;s coming up</h1>", "Citizen Held Record · Upcoming Schedule")
    block = coming_up_timeline(rows, iso)
    anchor = r"<h2>Past their date, not yet scored</h2>"
    return _upsert_block(text, TIMELINE_START, TIMELINE_END, block, anchor, insert_after=False)
