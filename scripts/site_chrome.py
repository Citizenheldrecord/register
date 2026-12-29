#!/usr/bin/env python3
"""Shared site chrome helpers for Citizen Held Record register pages (Barry go t5968u, 26 December 2026).

Provides:
  - Unified navigation bar across all doorway/HTML pages (including Questions and Intake)
  - Open Graph / X preview tags and meta descriptions
  - Dynamic upcoming scoring-wave spotlight for index.html and start/index.html
  - Open question card metadata enrichment (Owner, Date, Primary) on questions.html

Display only: reads data/entries.csv and sources/*.md; never modifies canonical rows.
"""
from __future__ import annotations

import collections, csv, datetime as dt, html as _html, re, sys
from pathlib import Path

BASE_URL = "https://register.sovereignrealism.ca/"
OG_IMAGE = BASE_URL + "assets/og-card.png"
URL_RE = re.compile(r"https?://[^\s;\"'\]<>|]+")

MONTHS_FULL = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

NAV_ITEMS = (
    ("what.html", "What this is"),
    ("how.html", "How it works"),
    ("coming-up.html", "What's coming up"),
    ("scored.html", "What's been scored"),
    ("questions.html", "Questions"),
    ("beats.html", "Beats"),
    ("simple-view/index.html", "Simple view"),
    ("index.html", "The register"),
    ("intake.html", "Intake"),
    ("method.html", "Method"),
    ("plain-english.html", "Plain English"),
)

PAGE_META = {
    "index.html": (
        "The Register | Citizen Held Record",
        "A citizen-held public record of government promises, each written as a dated test and scored PASS or FAILED against primary sources.",
        BASE_URL,
    ),
    "start/index.html": (
        "Sovereign Realism | Citizen Held Record",
        "Public scoreboard of government promises, written as dated tests before results are known and scored against official records.",
        BASE_URL + "start/",
    ),
    "what.html": (
        "What this is | Citizen Held Record",
        "What the Citizen Held Record tracks: dated public promises scored PASS or FAILED against primary official documents.",
        BASE_URL + "what.html",
    ),
    "how.html": (
        "How it works | Citizen Held Record",
        "How promises enter the register, how pass and fail tests are written, and how each row is scored on its date.",
        BASE_URL + "how.html",
    ),
    "coming-up.html": (
        "What's coming up | Citizen Held Record",
        "Upcoming scoring dates and waves on the Citizen Held Record, listed in date order from the live register.",
        BASE_URL + "coming-up.html",
    ),
    "scored.html": (
        "What's been scored | Citizen Held Record",
        "Every PASS and FAILED verdict scored on the Citizen Held Record, broken down by section, owner, and blocking layer.",
        BASE_URL + "scored.html",
    ),
    "questions.html": (
        "Questions this week | Citizen Held Record",
        "Questions a reporter can put to the official who owns a dated public promise, each tied to one register row and its primary source.",
        BASE_URL + "questions.html",
    ),
    "beats.html": (
        "Beats and dossiers | Citizen Held Record",
        "Open and scored register promises grouped by policy beat for reporters and researchers.",
        BASE_URL + "beats.html",
    ),
    "intake.html": (
        "Intake, rejects and challenges | Citizen Held Record",
        "How the desk trawls official primary sources, counts rejected candidates, and handles challenges to scored rows.",
        BASE_URL + "intake.html",
    ),
    "register.html": (
        "The register | Citizen Held Record",
        "Direct access to the Citizen Held Record data files, checksums, and public mirror.",
        BASE_URL + "register.html",
    ),
    "method.html": (
        "How the register works | Citizen Held Record",
        "Scoring rules, date-basis definitions, and primary-source verification standards for the Citizen Held Record.",
        BASE_URL + "method.html",
    ),
    "plain-english.html": (
        "Plain English | Citizen Held Record",
        "A plain-English summary of the Citizen Held Record, current score counts, and key promises to watch.",
        BASE_URL + "plain-english.html",
    ),
    "simple-view/index.html": (
        "Register, simple view | Citizen Held Record",
        "One line per promise: searchable plain-text view of every row on the Citizen Held Record with primary sources and linked essays.",
        BASE_URL + "simple-view/",
    ),
}


def _esc(s: str) -> str:
    return _html.escape(str(s or ""), quote=True)


def _clean_text(s: str) -> str:
    s = (s or "").replace("\u2014", ", ").replace("\u2013", " to ").replace("\u2018", "'").replace("\u2019", "'")
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("%", " per cent")
    return re.sub(r"\s+", " ", s).replace(" ,", ",").strip()


def _nav_href(target_rel: str, page_rel: str) -> str:
    if page_rel == "simple-view/index.html":
        return "index.html" if target_rel == "simple-view/index.html" else "../" + target_rel
    if "/" in page_rel:
        return "../" + target_rel
    return target_rel


def render_nav(page_rel: str) -> str:
    items = []
    for rel, label in NAV_ITEMS:
        href = _nav_href(rel, page_rel)
        cur = ' aria-current="page"' if rel == page_rel else ""
        items.append(f'<li><a href="{_esc(href)}"{cur}>{_esc(label)}</a></li>')
    return '<nav class="pages" aria-label="Pages">\n      <ol>\n        ' + "".join(items) + '\n      </ol>\n    </nav>'


def apply_unified_nav(text: str, page_rel: str) -> str:
    new_nav = render_nav(page_rel)
    out, n = re.subn(r'<nav class="pages"[^>]*>.*?</nav>', lambda _m: new_nav, text, count=1, flags=re.S)
    return out if n == 1 else text


def render_social_meta(page_rel: str) -> str:
    title, desc, url = PAGE_META.get(
        page_rel,
        ("Citizen Held Record", "Public register of dated, testable government promises.", BASE_URL + page_rel),
    )
    lines = [
        "<!-- SOCIAL-META -->",
        f'<meta property="og:site_name" content="Citizen Held Record">',
        f'<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{_esc(title)}">',
        f'<meta property="og:description" content="{_esc(desc)}">',
        f'<meta property="og:url" content="{_esc(url)}">',
        f'<meta property="og:image" content="{_esc(OG_IMAGE)}">',
        f'<meta property="og:image:width" content="1200">',
        f'<meta property="og:image:height" content="630">',
        f'<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{_esc(title)}">',
        f'<meta name="twitter:description" content="{_esc(desc)}">',
        f'<meta name="twitter:image" content="{_esc(OG_IMAGE)}">',
        "<!-- /SOCIAL-META -->",
    ]
    return "\n".join(lines)


def apply_social_meta(text: str, page_rel: str) -> str:
    _, desc, _ = PAGE_META.get(
        page_rel,
        ("Citizen Held Record", "Public register of dated, testable government promises.", BASE_URL + page_rel),
    )
    # Ensure meta description exists once
    if re.search(r'<meta\s+name="description"', text, flags=re.I):
        text = re.sub(
            r'<meta\s+name="description"\s+content="[^"]*"\s*/?>',
            lambda _m: f'<meta name="description" content="{_esc(desc)}">',
            text,
            count=1,
            flags=re.I,
        )
    else:
        text = re.sub(
            r"(</title>)",
            lambda m: m.group(1) + f'\n<meta name="description" content="{_esc(desc)}">',
            text,
            count=1,
            flags=re.I,
        )
    block = render_social_meta(page_rel)
    if "<!-- SOCIAL-META -->" in text and "<!-- /SOCIAL-META -->" in text:
        return re.sub(r"<!-- SOCIAL-META -->.*?<!-- /SOCIAL-META -->", lambda _m: block, text, count=1, flags=re.S)
    return re.sub(r"</head>", lambda _m: block + "\n</head>", text, count=1, flags=re.I)


def _long_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso[:10])
    return f"{d.day} {MONTHS_FULL[d.month]} {d.year}"


def build_wave_spotlight(root: Path, today: str, page_rel: str) -> str:
    tools_dir = "/workspace/sovereign-realism/tools"
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import check_public_page_counts as cpc

    rows = cpc.read_csv(root / "data" / "entries.csv")
    states = cpc.count_states(rows, today[:10])["state"]
    by_date = collections.Counter()
    for r in rows:
        sd = (r.get("sort_date") or "").strip()
        if states.get(r["id"]) == "Open" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", sd) and sd >= today[:10] and not sd.startswith("9999"):
            by_date[sd] += 1
    top = sorted(by_date.items())[:2]
    if not top:
        return ""
    href = _nav_href("coming-up.html", page_rel)
    if len(top) >= 2:
        d1, c1 = top[0]
        d2, c2 = top[1]
        p1 = "promise scores" if c1 == 1 else "promises score"
        msg = f'{c1} {p1} on {_long_date(d1)}; {c2} more on {_long_date(d2)}.'
    else:
        d1, c1 = top[0]
        p1 = "promise scores" if c1 == 1 else "promises score"
        msg = f'{c1} {p1} on {_long_date(d1)}.'
    return (
        f'<!-- WAVE-SPOTLIGHT --><p class="wave-spotlight"><strong>Next scoring waves:</strong> '
        f"{_esc(msg)} <a href=\"{_esc(href)}\">See what's coming up</a>.</p><!-- /WAVE-SPOTLIGHT -->"
    )


def apply_wave_spotlight(text: str, root: Path, today: str, page_rel: str) -> str:
    block = build_wave_spotlight(root, today, page_rel)
    if not block:
        return text
    if "<!-- WAVE-SPOTLIGHT -->" in text and "<!-- /WAVE-SPOTLIGHT -->" in text:
        return re.sub(r"<!-- WAVE-SPOTLIGHT -->.*?<!-- /WAVE-SPOTLIGHT -->", lambda _m: block, text, count=1, flags=re.S)
    if page_rel == "index.html":
        out, n = re.subn(
            r'(<p class="lead-test">.*?</p>)',
            lambda m: m.group(1) + "\n    " + block,
            text,
            count=1,
            flags=re.S,
        )
        return out if n == 1 else text
    if page_rel == "start/index.html":
        out, n = re.subn(
            r"(<h2>The register today</h2>\s*<p>.*?</p>)",
            lambda m: m.group(1) + "\n" + block,
            text,
            count=1,
            flags=re.S,
        )
        return out if n == 1 else text
    return text


def _primary_url_for_row(root: Path, row: dict) -> str:
    rid = (row.get("id") or "").strip()
    src_p = root / "sources" / f"{rid}.md"
    if src_p.is_file():
        for line in src_p.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().startswith("- Primary URL:"):
                urls = [u.rstrip(".,)") for u in URL_RE.findall(line)]
                if urls:
                    return urls[0]
    for col in ("date_source", "measure"):
        urls = [u.rstrip(".,)") for u in URL_RE.findall(row.get(col) or "")]
        if urls:
            return urls[0]
    return ""


CARD_RE = re.compile(r'<li id="q-([^"]+)">.*?(?=\n<li id="q-|\Z)', re.S)


def _posted_x_urls(text: str, root: Path) -> dict[str, str]:
    """{row id: X URL} from the questions memory block, else from the same source it uses (the desk ship log)."""
    out: dict[str, str] = {}
    for m in re.finditer(r'<span class="meta">Posted on X [^:]+: <a href="([^"]+)">.*?</a>\. Row: <a href="index\.html#row-([^"]+)">', text, re.S):
        out.setdefault(m.group(2), m.group(1))
    if out:
        return out
    try:
        sys.path.insert(0, "/workspace/sovereign-realism/tools")
        import check_question_cards as cqc  # noqa: E402
        rows = list(csv.DictReader(open(root / "data" / "entries.csv", encoding="utf-8-sig", newline="")))
        ids = cqc.base_ids({r["id"]: r for r in rows if r.get("id")})
        ship = open("/workspace/sovereign-realism/reports/SHIP-LOG.csv", encoding="utf-8").read()
        for p in cqc.question_posts(ship):
            rid = cqc.resolve_row(p, ids, "/workspace/sovereign-realism")
            if rid:
                out.setdefault(rid, p["url"])
    except Exception:
        pass
    return out


def _scored_labels(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for r in csv.DictReader(open(root / "data" / "entries.csv", encoding="utf-8-sig", newline="")):
        m = re.match(r"(.+)-SCORED-\d+$", (r.get("id") or "").strip())
        sm = re.match(r"SCORED (\d{1,2} \w+ 20\d\d): (PASS|FAILED|RECORDED|RETIRED)", (r.get("status") or ""))
        if m and sm:
            out[m.group(1)] = "SCORED %s: %s" % (sm.group(1), sm.group(2))
    return out


def enrich_open_questions(text: str, root: Path) -> str:
    """Ensure every question card on questions.html (open and scored lists) is closed and carries Owner, Date and
    Primary, plus its Posted on X link when the question was posted. Values already on a card are kept as they are
    (hand-chosen Owner, Date and Primary are never overwritten); missing ones are filled from the register and the
    sources record. A card in the open list whose row is now scored moves to the scored list with its details."""
    lists = {}
    for name in ("questions-open", "questions-scored"):
        m = re.search(r'(<ol class="questions ' + name + r'">\n)(.*?)(\n</ol>)', text, flags=re.S)
        if m:
            lists[name] = m
    if not lists:
        return text
    rows = list(csv.DictReader(open(root / "data" / "entries.csv", encoding="utf-8-sig", newline="")))
    byid = {r["id"].strip(): r for r in rows}
    xurls = _posted_x_urls(text, root)
    scored = _scored_labels(root)

    def _fix_card(card: str, rid: str) -> str:
        row = byid.get(rid)
        body = card.strip()
        pm = re.search(r"(<p><strong>.*?</strong></p>)", body, flags=re.S)
        if not pm:
            return card
        q_html = pm.group(1)
        rm = re.search(r"<li>Row:.*?</li>", body)
        row_li = rm.group(0) if rm else f'<li>Row: <a href="index.html#row-{_esc(rid)}">{_esc(rid)}</a> (LIVE, not yet scored)</li>'
        items = [row_li]
        for key in ("Owner", "Date", "Primary"):
            em = re.search(r"<li>" + key + r":.*?</li>", body)
            if em:
                items.append(em.group(0))
            elif row:
                if key == "Owner":
                    owner = _clean_text(row.get("owner") or "")
                    if owner:
                        items.append(f"<li>Owner: {_esc(owner)}</li>")
                elif key == "Date":
                    sdate = _clean_text(row.get("scoring_date") or "")
                    if sdate:
                        items.append(f"<li>Date: {_esc(sdate)}</li>")
                else:
                    purl = _primary_url_for_row(root, row)
                    if purl:
                        items.append(f'<li>Primary: <a href="{_esc(purl)}">{_esc(purl)}</a></li>')
        xm = re.search(r"<li>Posted on X:.*?</li>", body)
        if xm:
            items.append(xm.group(0))
        elif rid in xurls:
            items.append(f'<li>Posted on X: <a href="{_esc(xurls[rid])}">{_esc(xurls[rid])}</a></li>')
        return f'<li id="q-{_esc(rid)}">{q_html}<ul>' + "".join(items) + "</ul></li>"

    fixed = {}
    moved = []
    for name, m in lists.items():
        out = []
        for cm in CARD_RE.finditer(m.group(2)):
            rid = cm.group(1)
            card = _fix_card(cm.group(0), rid)
            if name == "questions-open" and "questions-scored" in lists and (rid in scored or "(SCORED " in card):
                if rid in scored and "(LIVE, not yet scored)" in card:
                    card = card.replace("(LIVE, not yet scored)", "(%s)" % scored[rid], 1)
                moved.append(card)
            else:
                out.append(card)
        fixed[name] = out
    if moved:
        fixed["questions-scored"].extend(moved)
    # replace from the end so earlier offsets stay valid
    for name, m in sorted(lists.items(), key=lambda kv: kv[1].start(), reverse=True):
        block = m.group(1) + "\n".join(fixed[name]) + m.group(3)
        text = text[:m.start()] + block + text[m.end():]
    return text


def apply_all_chrome(root: Path, today: str, dry: bool = False) -> list[str]:
    """Apply unified nav, social meta, wave spotlight, and open-question metadata across all site pages."""
    written = []
    for rel in PAGE_META:
        p = root / rel
        if not p.is_file():
            continue
        old = p.read_text(encoding="utf-8")
        new = apply_unified_nav(old, rel)
        new = apply_social_meta(new, rel)
        if rel in ("index.html", "start/index.html"):
            new = apply_wave_spotlight(new, root, today, rel)
        if rel == "questions.html":
            new = enrich_open_questions(new, root)
        if new != old:
            if not dry:
                p.write_text(new, encoding="utf-8")
            written.append(rel)
    return written
# fix-pack-2026-12-29 (go t6251s30746)
