"""Grouped view of the register front page (Barry accepted t5753u, 24 December 2026 6:36 AM CST,
on the presentation review of t5751u). Display only: reads data/entries.csv and
simple-view/simple-rows.csv, writes page furniture only, never entries.csv.

One line per promise, in seven closed groups, with each scoring entry folded into the
promise it scores (the promise's detail view links its scoring entry). Built by
scripts/build_register.py on every build, as at the build date, so the groups carry the
same count date as the rest of the page. The states are the page's own states
(regcore.count_states), the same ones behind "Status at a glance".
"""
import csv, html, os
from datetime import date, timedelta
import regcore as rc

E = html.escape
GROUPS = (
    ("past", "Past their date, not yet scored"),
    ("soon", "Due in the next 30 days"),
    ("later", "Still waiting, later than 30 days"),
    ("failed", "Failed"),
    ("passed", "Passed"),
    ("recorded", "Recorded as fact"),
    ("other", "Replaced, proposed or repeating"),
)
LABEL = {"Open": "Open", "Due": "Past date", "PASS": "Passed", "FAILED": "Failed", "Recorded": "Recorded",
         "Replaced": "Replaced", "Proposed": "Proposed", "Repeating": "Repeating"}
PILL = {"Open": "open", "Due": "due", "PASS": "pass", "FAILED": "failed", "Recorded": "recorded",
        "Replaced": "other", "Proposed": "other", "Repeating": "other"}


def _simple_promises(root):
    p = os.path.join(root, "simple-view", "simple-rows.csv")
    if not os.path.exists(p):
        return {}
    return {r["id"]: r.get("promise") or "" for r in csv.DictReader(open(p, encoding="utf-8", newline=""))}


def _day(r):
    try:
        return date.fromisoformat((r.get("sort_date") or "")[:10])
    except ValueError:
        return None


def _short(text, n=120):
    t = (text or "").strip()
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0] + "..."
    return t[0].upper() + t[1:] if t else t


def split(rows, iso):
    """Return (groups dict key -> [rows], state map, counts) as at iso."""
    today = date.fromisoformat(iso)
    c = rc.count_states(rows, iso)
    st = c["state"]
    g = {k: [] for k, _ in GROUPS}
    for r in rows:
        s = st.get(r["id"])
        if s is None:
            continue
        if s in ("Open", "Due"):
            d = _day(r)
            if d and d < today:
                g["past"].append(r)
            elif d and d <= today + timedelta(days=30):
                g["soon"].append(r)
            else:
                g["later"].append(r)
        elif s == "FAILED":
            g["failed"].append(r)
        elif s == "PASS":
            g["passed"].append(r)
        elif s == "Recorded":
            g["recorded"].append(r)
        else:
            g["other"].append(r)
    for k in ("past", "soon", "later"):
        g[k].sort(key=lambda r: (r.get("sort_date") or "", r["id"]))
    for k in ("failed", "passed", "recorded", "other"):
        g[k].sort(key=lambda r: (r.get("sort_date") or "", r["id"]), reverse=True)
    n = sum(len(v) for v in g.values())
    if n != c["promises"]:
        raise rc.Fail("GROUPED VIEW COUNT MISMATCH: %d promises in groups, %d promises counted" % (n, c["promises"]))
    return g, st, c


def _followers(rows, st):
    """promise id -> ids of the scoring entries and later rows that followed it."""
    out = {}
    for r in rows:
        if r["id"] in st:
            continue
        b = (r.get("supersedes_id") or "").strip() or (r.get("follows_id") or "").strip()
        if b in st:
            out.setdefault(b, []).append(r["id"])
    return out


def block(rows, iso, root):
    g, st, c = split(rows, iso)
    simple = _simple_promises(root)
    fixes = {}
    try:
        import reading_aids as ra
        fixes = ra.display_fixes(rows)
    except Exception:
        fixes = {}
    followed = _followers(rows, st)
    today = date.fromisoformat(iso)
    end = (today + timedelta(days=30)).isoformat()

    def owner(r):
        return fixes.get(r["id"], {}).get("owner", r.get("owner") or "")

    def line(r):
        s = st[r["id"]]
        d = _day(r)
        ds = rc.short_date(d.isoformat()) if d and d.year != 9999 else (r.get("scoring_date") or "")
        text = _short(simple.get(r["id"]) or r.get("test") or "")
        fol = followed.get(r["id"])
        extra = ' <span class="gv-sc">scored in %s</span>' % E(", ".join(fol)) if fol else ""
        href = "#row-" + E(r["id"]).replace("/", "%2F")
        return ('<li><a class="gv-line" href="%s"><span class="gv-top"><span class="gv-d">%s</span>'
                '<span class="gv-pill %s">%s</span></span><span class="gv-p">%s</span>'
                '<span class="gv-o">%s <span class="gv-id">%s</span>%s</span></a></li>'
                % (href, E(ds), PILL.get(s, "other"), E(LABEL.get(s, s)), E(text), E(owner(r)), E(r["id"]), extra))

    def group(key, title, sub=""):
        items = g[key]
        body = '<ul class="gv-lines">%s</ul>' % "".join(line(r) for r in items) if items else '<p class="gv-sub">None.</p>'
        return ('<details class="gv-group" data-group="%s"><summary><span>%s</span><span class="gv-n">%d</span></summary>%s%s</details>'
                % (key, E(title), len(items), ('<p class="gv-sub">%s</p>' % E(sub)) if sub else "", body))

    months = []
    for r in g["later"]:
        d = _day(r)
        k = ("%s %d" % (rc.MONTHS[d.month - 1], d.year)) if d and d.year != 9999 else "No fixed date"
        if not months or months[-1][0] != k:
            months.append((k, []))
        months[-1][1].append(r)
    later = ('<details class="gv-group" data-group="later"><summary><span>Still waiting, later than 30 days</span>'
             '<span class="gv-n">%d</span></summary>%s</details>'
             % (len(g["later"]), "".join(
                 '<details class="gv-month"><summary><span>%s</span><span class="gv-n">%d</span></summary><ul class="gv-lines">%s</ul></details>'
                 % (E(k), len(v), "".join(line(r) for r in v)) for k, v in months)))

    n = {k: sum(1 for v in st.values() if v == k) for k in ("PASS", "FAILED", "Recorded", "Open", "Due")}
    score = ('<div class="gv-score"><b>%d promises</b>: %d passed, %d failed, %d recorded as fact, %d waiting for their date, '
             'as at %s.<div class="gv-chips"><a class="gv-chip" href="#every-entry" data-gv-open="q">Search</a>'
             '<a class="gv-chip" href="#every-entry" data-gv-open="f-section">Section</a>'
             '<a class="gv-chip" href="#every-entry" data-gv-open="f-owner">Owner</a></div></div>'
             % (c["promises"], n["PASS"], n["FAILED"], n["Recorded"], n["Open"] + n["Due"], rc.long_date(iso)))
    parts = [score,
             group("past", "Past their date, not yet scored"),
             group("soon", "Due in the next 30 days", "to " + rc.long_date(end)),
             later,
             group("failed", "Failed"),
             group("passed", "Passed"),
             group("recorded", "Recorded as fact"),
             group("other", "Replaced, proposed or repeating")]
    foot = ('<p class="gv-foot"><b>Full record:</b> <a href="#every-entry" data-gv-open="">Show every entry as it is today, all %d rows</a><br>'
            '<a href="#every-entry" data-gv-dl="dlcsv">Download CSV (whole table)</a> &middot; '
            '<a href="#every-entry" data-gv-dl="dljson">Download JSON (whole table)</a> &middot; '
            '<a href="simple-view/index.html">Simple view: one line per promise</a></p>' % len(rows))
    parts.append(foot)
    return '<!-- GROUPED-VIEW --><section class="grouped-view" id="grouped-view" aria-label="Promises by group">\n%s\n</section><!-- /GROUPED-VIEW -->\n' % "\n".join(parts), g
