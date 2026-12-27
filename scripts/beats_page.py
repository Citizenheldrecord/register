#!/usr/bin/env python3
"""Beats and dossiers page (beats.html), auto-built from data/entries.csv,
data/essay-links.csv, data/row-annotations.csv and questions.html
(Barry go t5823u, GO-1242, 24 December 2026). Display only: never writes entries.csv.

Groups the desk's core recurring beats onto one fast, section-anchored page:
live tests on the clock, scored PASS/FAILED results, linked Sovereign Realism
essays, and matching weekly questions.

  python3 scripts/beats_page.py [--root DIR] [--today YYYY-MM-DD] [--built STAMP] [--update-id ID] [--write]
"""
from __future__ import annotations

import argparse, csv, datetime as dt, hashlib, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

CST = dt.timezone(dt.timedelta(hours=-6), "CST")
REG_BASE = "https://register.sovereignrealism.ca/"

# (slug, title, short desk note, keyword patterns)
BEATS = [
    (
        "arctic-defence",
        "Arctic, NORAD and Defence",
        "Northern basing, NORAD modernization, submarines, procurement timelines and Arctic infrastructure.",
        [r"\bNORAD\b", r"\bNNBI\b", r"Arctic", r"Nanisivik", r"Iqaluit", r"Yellowknife",
         r"Goose Bay", r"\bDND\b", r"National Defence", r"submarine", r"F-35", r"defence",
         r"NATO", r"radar", r"icebreaker"],
    ),
    (
        "energy-ccs",
        "Energy, Carbon Capture and Climate",
        "Pathways carbon capture, emissions caps, clean electricity rules, pipelines, LNG and nuclear.",
        [r"carbon capture", r"\bCCUS\b", r"\bCCS\b", r"Pathways", r"emissions", r"\bECCC\b",
         r"clean electricity", r"pipeline", r"\bLNG\b", r"oil sands", r"\bCER\b",
         r"net-zero", r"methane", r"\bCDR\b", r"nuclear", r"\bSMR\b", r"oil and gas"],
    ),
    (
        "trade-corridors",
        "Trade Corridors, Tariffs and Foreign Deals",
        "USMCA/CUSMA, China EV and tariff quotas, India CEPA, Taiwan, EU CBAM and port corridors.",
        [r"tariff", r"\bUSMCA\b", r"\bCUSMA\b", r"\bCEPA\b", r"corridor", r"\bPort of\b",
         r"\bEV\b.*quota|electric vehicle", r"\bMOFCOM\b", r"Beijing", r"China", r"India",
         r"Taiwan", r"\bCBAM\b", r"steel", r"canola", r"lumber", r"trade deal"],
    ),
    (
        "title-cowichan",
        "Title, DRIPA and Cowichan",
        "Aboriginal title, fee simple, DRIPA, Gitxaala, SCC docket 42200, Crown land and settlements.",
        [r"Cowichan", r"\bDRIPA\b", r"Gitxaala", r"fee simple", r"Aboriginal title",
         r"UNDRIP", r"42200", r"Indigenous", r"First Nation", r"Crown land", r"Haida"],
    ),
    (
        "fiscal-debt",
        "Fiscal, Debt, Housing and Spending",
        "Federal budgets, deficits, debt service, PBO projections, CMHC, mortgages and homelessness.",
        [r"deficit", r"Budget 202", r"debt", r"Finance Canada", r"mortgage", r"\bCMHC\b",
         r"housing", r"homelessness", r"\bPBO\b", r"fiscal", r"tax", r"spending review",
         r"estimates", r"inflation"],
    ),
    (
        "governance-speech",
        "Governance, Digital Rules and Speech",
        "Major bills (C-39, C-22, C-2, C-63), Treasury Board red-tape directives, CRTC, digital ID and speech.",
        [r"\bC-39\b", r"\bC-22\b", r"\bC-11\b", r"\bC-18\b", r"\bC-2\b", r"\bC-63\b",
         r"online harms", r"digital ID", r"digital identity", r"Foreign Influence",
         r"Treasury Board", r"red tape", r"Cabinet Directive", r"\bCDRC\b", r"\bCRTC\b",
         r"protest", r"speech", r"censorship", r"\bAI\b"],
    ),
    (
        "minerals-industry",
        "Critical Minerals, Auto and Industry",
        "Critical minerals, battery plants, Stellantis, Northvolt, Sherritt, quantum and industrial subsidies.",
        [r"critical mineral", r"lithium", r"nickel", r"cobalt", r"Sherritt", r"battery",
         r"Stellantis", r"Northvolt", r"Volkswagen", r"auto", r"semiconductor", r"quantum",
         r"\bISED\b", r"mine", r"mining", r"rare earth", r"uranium"],
    ),
]


def clean_text(s: str) -> str:
    s = (s or "").replace("\u2014", ", ").replace("\u2013", " to ")
    s = s.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("%", " per cent")
    return re.sub(r"\s+", " ", s).strip()


def esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def short_test(s: str, limit: int = 165) -> str:
    t = clean_text(s)
    t = re.sub(r"^PASS[^:]{0,20}:\s*", "", t)
    t = re.sub(r"\s*FAILED:.*$", "", t)
    t = t.strip().rstrip(".")
    if len(t) > limit:
        t = t[: limit - 3].rstrip(" ,;:") + "..."
    return t


def citation_for(r: dict[str, str]) -> str:
    st = short_test(r.get("test", ""), 140)
    due = clean_text(r.get("scoring_date", "")) or "TBD"
    owner = clean_text(r.get("owner", "")) or "unspecified"
    return "%s | %s (scores %s; owner: %s) | %s#%s" % (r["id"], st, due, owner, REG_BASE, r["id"])


def parse_questions(root: Path) -> dict[str, list[dict[str, str]]]:
    """Return {row_id: [{qid, text, x_url}]} parsed from questions.html."""
    p = root / "questions.html"
    out = defaultdict(list)
    if not p.is_file():
        return out
    html = p.read_text(encoding="utf-8")
    for m in re.finditer(r'<li id="(q-[^"]+)">(.*?)(?=<li id="q-|<\/ol>)', html, re.S):
        qid, body = m.group(1), m.group(2)
        qm = re.search(r"<p><strong>(.*?)</strong></p>", body, re.S)
        rm = re.search(r'Row:\s*<a href="index.html#row-([^"]+)">', body)
        xm = re.search(r'Posted on X:\s*<a href="([^"]+)">', body)
        if qm and rm:
            qtext = clean_text(re.sub(r"<[^>]+>", "", qm.group(1)))
            rid = rm.group(1).strip()
            out[rid].append({"qid": qid, "text": qtext, "x_url": xm.group(1).strip() if xm else ""})
    return out


def parse_essay_date_iso(d: str) -> str:
    m = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", (d or "").strip())
    if not m:
        return ""
    months = {
        "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
        "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
        "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    }
    mo = months.get(m.group(2).lower(), 0)
    if not mo:
        return ""
    return "%04d-%02d-%02d" % (int(m.group(3)), mo, int(m.group(1)))


def render_row_li(r: dict[str, str], st: str, anns: dict[str, dict[str, str]]) -> str:
    rid = r["id"]
    ann = anns.get(rid, {})
    desc = short_test(ann.get("summary") or r.get("test", ""), 165)
    owner = clean_text(r.get("owner", ""))
    due = clean_text(r.get("scoring_date", ""))
    tag_cls = "pass" if st == "PASS" else ("failed" if st == "FAILED" else ("due" if st == "Due" else "open"))
    tag_lab = "Passed" if st == "PASS" else ("Failed" if st == "FAILED" else ("Past date" if st == "Due" else "Open"))
    cite = citation_for(r)
    return (
        '<li><span class="tag %s">%s</span> '
        '<a href="index.html#row-%s"><b>%s</b></a>: %s '
        '<button type="button" class="cite-btn" data-cite-text="%s">Copy citation</button>'
        '<span class="meta">Owner: %s. Scoring date: %s.</span></li>'
        % (esc(tag_cls), esc(tag_lab), esc(rid), esc(rid), esc(desc), esc(cite), esc(owner), esc(due))
    )


def build_html(root: Path, today: str, built: str = "", update_id: str = "") -> tuple[str, list[dict]]:
    ent_path = root / "data" / "entries.csv"
    raw = ent_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    rows = counts.read_csv(ent_path)
    c = counts.count_states(rows, today)
    by = {r["id"]: r for r in rows}

    anns = {}
    ann_path = root / "data" / "row-annotations.csv"
    if ann_path.is_file():
        with ann_path.open(encoding="utf-8", newline="") as f:
            anns = {r["id"]: r for r in csv.DictReader(f) if r.get("id")}

    essays_by_id = defaultdict(list)
    el_path = root / "data" / "essay-links.csv"
    if el_path.is_file():
        with el_path.open(encoding="utf-8", newline="") as f:
            for er in csv.DictReader(f):
                if er.get("id") and er.get("essay_url"):
                    essays_by_id[er["id"]].append(er)

    q_by_id = parse_questions(root)
    # Fail loudly instead of silently dropping the "Questions on the board" blocks (GO-1242) when
    # questions.html has question cards but none could be read (broken parser, 27 December 2026).
    _qp = root / "questions.html"
    if _qp.is_file() and not q_by_id and re.search(r'<li id="q-', _qp.read_text(encoding="utf-8")):
        raise SystemExit("BEATS PAGE FAILED: questions.html has question cards but parse_questions read none; the Questions on the board blocks would be dropped")

    if not built:
        built = dt.datetime.now(CST).strftime("%Y-%m-%d %H:%M CST")
    letter = " (update %s)" % update_id if update_id else ""

    nav_chips = []
    sections = []
    summary_stats = []

    for slug, title, note, pats in BEATS:
        rx = re.compile("|".join(pats), re.I)
        live_rows, scored_rows = [], []
        ess_map = {}
        qs = []
        seen_q = set()

        for rid, st in c["state"].items():
            r = by[rid]
            blob = " ".join([rid, r.get("test", ""), r.get("owner", ""), r.get("argument", ""), r.get("measure", "")])
            if not rx.search(blob):
                continue
            if st in ("Open", "Due"):
                live_rows.append((r, st))
            elif st in ("PASS", "FAILED"):
                scored_rows.append((r, st))
            for er in essays_by_id.get(rid, []):
                u = er["essay_url"].strip()
                if u not in ess_map:
                    ess_map[u] = {
                        "url": u,
                        "title": clean_text(er.get("essay_title") or u),
                        "date": clean_text(er.get("essay_live_date") or ""),
                        "iso": parse_essay_date_iso(er.get("essay_live_date") or ""),
                    }
            for q in q_by_id.get(rid, []):
                if q["qid"] not in seen_q:
                    seen_q.add(q["qid"])
                    qs.append((rid, q))

        live_rows.sort(key=lambda pair: (pair[0].get("sort_date") or "9999-99-99", pair[0]["id"]))
        scored_rows.sort(key=lambda pair: (pair[0].get("sort_date") or "", pair[0]["id"]), reverse=True)
        ess_list = sorted(ess_map.values(), key=lambda e: (e["iso"], e["title"]), reverse=True)

        p_cnt = sum(1 for _, st in scored_rows if st == "PASS")
        f_cnt = sum(1 for _, st in scored_rows if st == "FAILED")
        l_cnt = len(live_rows)
        summary_stats.append({
            "slug": slug, "title": title, "live": l_cnt, "pass": p_cnt, "failed": f_cnt,
            "essays": len(ess_list), "questions": len(qs),
        })

        nav_chips.append(
            '<a class="beat-chip" href="#beat-%s">%s <span class="beat-chip-meta">%d live, %d passed, %d failed</span></a>'
            % (esc(slug), esc(title), l_cnt, p_cnt, f_cnt)
        )

        # Live rows block (show first 10, rest in <details>)
        if live_rows:
            top_live = "".join(render_row_li(r, st, anns) for r, st in live_rows[:10])
            rest_live = ""
            if len(live_rows) > 10:
                rest_live = (
                    '<details class="beat-more"><summary>Show all %d live tests on this beat</summary>'
                    '<ul class="list">%s</ul></details>'
                    % (len(live_rows), "".join(render_row_li(r, st, anns) for r, st in live_rows[10:]))
                )
            live_html = '<ul class="list">%s</ul>%s' % (top_live, rest_live)
        else:
            live_html = '<p class="small">No live tests on the clock.</p>'

        # Scored rows block
        if scored_rows:
            scored_html = '<ul class="list">%s</ul>' % "".join(render_row_li(r, st, anns) for r, st in scored_rows)
        else:
            scored_html = '<p class="small">No promises scored pass or fail on this beat yet.</p>'

        # Linked essays block (newest 8 inline, rest in <details>)
        if ess_list:
            def _eli(e):
                dt_s = (' <span class="small">(%s)</span>' % esc(e["date"])) if e["date"] else ""
                return '<li><a href="%s" target="_blank" rel="noopener">%s</a>%s</li>' % (esc(e["url"]), esc(e["title"]), dt_s)
            top_ess = "".join(_eli(e) for e in ess_list[:8])
            rest_ess = ""
            if len(ess_list) > 8:
                rest_ess = (
                    '<details class="beat-more"><summary>Show all %d linked essays</summary>'
                    '<ul class="list">%s</ul></details>'
                    % (len(ess_list), "".join(_eli(e) for e in ess_list[8:]))
                )
            ess_html = '<ul class="list">%s</ul>%s' % (top_ess, rest_ess)
        else:
            ess_html = '<p class="small">No linked essays recorded yet.</p>'

        # Matching weekly questions block
        if qs:
            q_lis = []
            for rid, q in qs:
                xlink = (' · <a href="%s" target="_blank" rel="noopener">Posted on X</a>' % esc(q["x_url"])) if q["x_url"] else ""
                q_lis.append(
                    '<li>%s <span class="meta">Row: <a href="index.html#row-%s">%s</a> · '
                    '<a href="questions.html#%s">Question card</a>%s</span></li>'
                    % (esc(q["text"]), esc(rid), esc(rid), esc(q["qid"]), xlink)
                )
            q_html = '<h3>Questions on the board (%d)</h3><ul class="list">%s</ul>' % (len(qs), "".join(q_lis))
        else:
            q_html = ""

        sections.append(
            '<section class="beat-card" id="beat-%s">'
            '<h2>%s</h2>'
            '<p>%s</p>'
            '<p class="beat-stats">'
            '<span class="tag open">%d live</span> '
            '<span class="tag pass">%d passed</span> '
            '<span class="tag failed">%d failed</span> '
            '<span class="small">%d linked essays</span>'
            '</p>'
            '<h3>Live tests on the clock (%d)</h3>%s'
            '<h3>Scored results (%d)</h3>%s'
            '<h3>Linked Sovereign Realism essays (%d)</h3>%s'
            '%s'
            '<p class="small"><a href="#top">Back to all beats</a></p>'
            '</section>'
            % (
                esc(slug), esc(title), esc(note),
                l_cnt, p_cnt, f_cnt, len(ess_list),
                l_cnt, live_html,
                len(scored_rows), scored_html,
                len(ess_list), ess_html,
                q_html,
            )
        )

    page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="canonical" href="https://register.sovereignrealism.ca/beats.html">
<title>Beats and dossiers | Citizen Held Record</title>
<link rel="stylesheet" href="assets/chr.css">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<script>
(function(){try{var m=localStorage.getItem("chr-theme")||"auto";
var d=m==="dark"||(m!=="light"&&window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches);
document.documentElement.setAttribute("data-theme", d?"dark":"light");}catch(e){}})();
</script>
</head>
<body class="page-shell" data-page="static" id="top">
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
        <li><a href="what.html">What this is</a></li><li><a href="how.html">How it works</a></li><li><a href="coming-up.html">What's coming up</a></li><li><a href="scored.html">What's been scored</a></li><li><a href="beats.html" aria-current="page">Beats</a></li><li><a href="simple-view/index.html">Simple view</a></li><li><a href="index.html">The register</a></li><li><a href="method.html">Method</a></li><li><a href="plain-english.html">Plain English</a></li>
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
<h1>Beats and dossiers</h1>
<p class="lead">Follow one recurring story across months without hunting through %d entries. Each beat gathers its live tests on the clock, scored pass and fail results, linked Sovereign Realism essays and weekly questions on one page.</p>
<p class="small">Counted on %s from <a href="data/entries.csv">data/entries.csv</a> and <a href="data/essay-links.csv">data/essay-links.csv</a>. A promise that crosses two beats appears on both; the canonical counts stay on <a href="scored.html">What's been scored</a>.</p>
<nav class="beats-nav" aria-label="Jump to a beat">
%s
</nav>
%s
<footer class="provenance">
<p>Built %s%s from the register's data file, https://register.sovereignrealism.ca/data/entries.csv (%d entries, sha256 %s). Same data on <a href="https://mirror.sovereignrealism.ca/beats.html">the mirror on Cloudflare Pages</a>.</p>
</footer>
</main>
<footer class="copyright"><p class="small">&copy; 2026 Barry Sharp. Sovereign Realism register. Licensed under <a href="https://creativecommons.org/licenses/by/4.0/" rel="license">CC BY 4.0</a>: share and adapt with credit. Full licence text: <a href="LICENSE">LICENSE</a>.</p>
<p class="small">First published by Barry Sharp in 2026. Every entry is dated, archived and kept in public history on <a href="https://github.com/Citizenheldrecord/register">GitHub</a> and <a href="https://mirror.sovereignrealism.ca/">the mirror on Cloudflare Pages</a>, so the record shows who built it and when.</p></footer>
<script src="assets/lib.js"></script>
<script src="assets/pages.js"></script>
</body>
</html>
""" % (
        len(rows),
        esc(counts.long_date(today)),
        chr(10).join(nav_chips),
        chr(10).join(sections),
        esc(built), esc(letter), len(rows), esc(sha),
    )
    return page, summary_stats


def refresh(root: Path, today: str, built: str = "", update_id: str = "", dry: bool = False) -> tuple[bool, list[dict]]:
    p = root / "beats.html"
    new, stats = build_html(root, today, built=built, update_id=update_id)
    old = p.read_text(encoding="utf-8") if p.is_file() else ""
    if new == old:
        return False, stats
    if not dry:
        p.write_text(new, encoding="utf-8")
    return True, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--built", default="")
    ap.add_argument("--update-id", default="")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    changed, stats = refresh(root, today, built=a.built, update_id=a.update_id, dry=not a.write)
    print("BEATS PAGE %s: %d beats (%s)" % (
        "WROTE" if a.write and changed else "DRY" if not a.write else "UNCHANGED",
        len(stats), ", ".join("%s=%d/%d/%d" % (s["slug"], s["live"], s["pass"], s["failed"]) for s in stats),
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
