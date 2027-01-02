#!/usr/bin/env python3
"""Display notes for passes based on evidence dated before the test was set.
Barry t6571u, 1 January 2027, GO-1418. Display only; never writes entries.csv.
Reviewed cases are identified in data/earlier-evidence-passes.csv. The evidence
date is read from the current scoring entry, and related results from the register.
Future scoring entries can also carry: Earlier evidence: 1 January 2026; test set: 1 February 2026.
"""
from __future__ import annotations
import argparse, csv, datetime, html, json, re, sys
from pathlib import Path
from urllib.parse import unquote, quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import regcore as rc

ROOT = Path(__file__).resolve().parents[1]
E = html.escape
MON = "(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)"
DATE = r"(?:\d{1,2} " + MON + r" \d{4}|\d{4}-\d{2}-\d{2})"
AUTO = re.compile(r"Earlier evidence:\s*(" + DATE + r");\s*test set:\s*(" + DATE + r")", re.I)
NOTE = re.compile(r"<!-- earlier-pass-note -->.*?<!-- /earlier-pass-note -->", re.S)
LIST = re.compile(r"<!-- EARLIER-PASS-LIST -->.*?<!-- /EARLIER-PASS-LIST -->\n?", re.S)
DATA = re.compile(r"<!-- EARLIER-PASS-DATA -->.*?<!-- /EARLIER-PASS-DATA -->\n?", re.S)
PAGES = ("index.html", "scored.html", "plain-english.html", "beats.html", "simple-view/index.html")


def read(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse(s):
    s = s.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return datetime.date.fromisoformat(s)
    d, m, y = s.split()
    months = [x[:3].lower() for x in rc.MONTHS]
    return datetime.date(int(y), months.index(m[:3].lower()) + 1, int(d))


def long(d):
    return rc.long_date(d.isoformat())


def join(ids):
    return ids[0] if len(ids) == 1 else ", ".join(ids[:-1]) + " and " + ids[-1]


def collect(root, today):
    root = Path(root)
    path = root / "data" / "earlier-evidence-passes.csv"
    rows = read(root / "data" / "entries.csv")
    by = {r["id"]: r for r in rows}
    state = rc.count_states(rows, today)["state"]
    closers = rc.closed_by(rows)
    cases = {}
    if path.is_file():
        for c in read(path):
            cases[c["id"]] = c
    for rid, st in state.items():
        sc = by.get(closers.get(rid, rid), by[rid])
        m = AUTO.search(sc.get("measure") or "")
        if st == "PASS" and m and rid not in cases:
            cases[rid] = dict(id=rid, evidence_text=m.group(1), evidence_kind="evidence",
                              test_set_date=parse(m.group(2)).isoformat(),
                              test_basis="the test was set on", related_tests="")
        elif st == "PASS" and rid not in cases:
            if re.search(r"\bpredat(?:e|es|ed)\s+the test\b", sc.get("measure") or "", re.I):
                raise rc.Fail("%s: scoring entry says its evidence predates the test; add it to data/earlier-evidence-passes.csv or write Earlier evidence: <date>; test set: <date>." % rid)

    out = {}
    for rid, c in cases.items():
        if state.get(rid) != "PASS":
            continue
        sc = by.get(closers.get(rid, rid), by[rid])
        evidence = c["evidence_text"]
        measure = sc.get("measure") or ""
        if evidence not in measure:
            raise rc.Fail("%s: earlier-evidence text is no longer in its scoring entry %s" % (rid, sc["id"]))
        dm = re.search(DATE, evidence)
        if not dm:
            raise rc.Fail("%s: no date in earlier-evidence text" % rid)
        ed = parse(dm.group(0))
        td = parse(c["test_set_date"])
        if ed >= td:
            raise rc.Fail("%s: evidence date %s does not predate test date %s" % (rid, ed, td))
        note = "Passed on its printed wording; the qualifying %s (%s) predates the test (%s %s)." % (
            c["evidence_kind"], long(ed), c["test_basis"], long(td))
        successors = [r["id"] for r in rows if r["id"] in state and (r.get("follows_id") or "").strip() == rid]
        related = [x for x in (c.get("related_tests") or "").split(";") if x]
        groups = {}
        for other in successors + [x for x in related if x not in successors]:
            if other not in state:
                raise rc.Fail("%s: related test %s is not a promise in the register" % (rid, other))
            st = state[other]
            other_sc = by.get(closers.get(other, other), by[other])
            if st in ("FAILED", "PASS"):
                m = re.match(r"SCORED (\d{1,2} [A-Za-z]+ \d{4})", other_sc.get("status") or "")
                when = long(parse(m.group(1))) if m else long(parse(other_sc.get("scoring_date") or by[other]["sort_date"]))
                result = ("failed" if st == "FAILED" else "passed") + " on " + when
            elif st in ("Open", "Due"):
                result = "not yet scored (due " + long(parse(by[other]["scoring_date"])) + ")"
            elif st == "Recorded":
                result = "recorded as fact"
            else:
                result = st.lower()
            kind = "dated successor" if other in successors else "related"
            groups.setdefault((kind, result), []).append(other)

        # Combine a single successor and related tests when they share a result.
        keys = list(groups)
        combined = False
        if len(keys) == 2 and keys[0][1] == keys[1][1] and keys[0][0] == "dated successor" and keys[1][0] == "related":
            a, b = groups[keys[0]], groups[keys[1]]
            note += " The dated successor %s %s and the related %s %s %s." % (
                "test" if len(a) == 1 else "tests", join(a),
                "test" if len(b) == 1 else "tests", join(b), keys[0][1])
            combined = True
        if not combined:
            for (kind, result), ids in groups.items():
                result2 = result
                if len(ids) > 1 and result.startswith("not yet"):
                    pass
                verb = "is" if len(ids) == 1 else "are"
                if result in ("recorded as fact", "replaced", "proposed", "repeating") or result.startswith("not yet"):
                    result2 = verb + " " + result
                note += " The %s %s %s %s." % (kind, "test" if len(ids) == 1 else "tests", join(ids), result2)
        out[rid] = dict(note=note, scoring_id=sc["id"])
    return out


def span(rid, notes, inline=False):
    style = "" if inline else "display:block;margin-top:0.35em;"
    text = (" (" + notes[rid]["note"] + ")") if inline else notes[rid]["note"]
    return '<!-- earlier-pass-note --><span class="earlier-pass-note" data-pass="%s" style="%sfont-weight:600">%s</span><!-- /earlier-pass-note -->' % (
        E(rid), style, E(text))


def href_id(fragment):
    for h in re.findall(r'href="([^"]*#row-[^"]+)"', fragment):
        yield unquote(html.unescape(h.split("#row-", 1)[1]))


def apply(name, text, notes):
    text = NOTE.sub("", text)
    text = LIST.sub("", text)
    text = DATA.sub("", text)

    def listing(prefix=""):
        if not notes:
            return ""
        items = "".join('<li><a href="%sindex.html#row-%s">%s</a>: %s</li>' % (
            prefix, E(quote(rid, safe="/")), E(rid), E(v["note"])) for rid, v in notes.items())
        return ('<!-- EARLIER-PASS-LIST --><section id="earlier-evidence-passes"><h2>Passes based on earlier evidence</h2>'
                '<p>These tests passed on their printed wording, using evidence dated before the test was set. '
                'The result does not by itself show that something new happened after the test was set.</p><ul>'
                + items + '</ul></section><!-- /EARLIER-PASS-LIST -->\n')

    if name == "index.html":
        def recent(m):
            block = m.group(0)
            def row(t):
                tr = t.group(0)
                for rid in href_id(tr):
                    if rid in notes:
                        # Put the note in the "What passed" cell.
                        cells = list(re.finditer(r"</td>", tr))
                        if len(cells) >= 3:
                            p = cells[2].start()
                            return tr[:p] + span(rid, notes) + tr[p:]
                return tr
            return re.sub(r"<tr>.*?</tr>", row, block, flags=re.S)
        text = re.sub(r'<div class="pass-col">.*?</table>', recent, text, flags=re.S)

        def grouped(m):
            a = m.group(0)
            if 'class="gv-pill pass"' not in a:
                return a
            for rid in href_id(a):
                if rid in notes:
                    return a[:-4] + span(rid, notes) + "</a>"
            return a
        text = re.sub(r'<a class="gv-line" href="[^"]+">.*?</a>', grouped, text, flags=re.S)

        # Keep the verified count block byte for byte. Show its notes directly before it;
        # assets/register.js also places each note beside its identifier when the page opens.
        if notes:
            marker = "<!-- BACKLOG -->"
            if text.count(marker) != 1:
                raise rc.Fail("index.html: count block start not found")
            items = "".join('<li><a href="index.html#row-%s">%s</a>: %s</li>' % (
                E(quote(rid, safe="/")), E(rid), E(v["note"])) for rid, v in notes.items())
            extra = ('<!-- earlier-pass-note --><div class="earlier-pass-summary"><p><strong>Passes based on earlier evidence</strong></p><ul>'
                     + items + '</ul></div><!-- /earlier-pass-note -->')
            text = text.replace(marker, extra + marker, 1)

        mapping = {rid: v["note"] for rid, v in notes.items()}
        for rid, v in notes.items():
            mapping[v["scoring_id"]] = v["note"]
        payload = json.dumps(mapping, ensure_ascii=True, sort_keys=True).replace("</", "<\\/")
        data = '<!-- EARLIER-PASS-DATA --><script type="application/json" id="earlier-pass-data">' + payload + '</script><!-- /EARLIER-PASS-DATA -->\n'
        anchor = '<script src="assets/register.js"></script>'
        if anchor not in text:
            raise rc.Fail("index.html: register script anchor not found")
        if notes:
            text = text.replace(anchor, data + anchor, 1)

    if name in ("scored.html", "beats.html"):
        def item(m):
            li = m.group(0)
            for rid in href_id(li):
                if rid in notes:
                    return li[:-5] + span(rid, notes) + "</li>"
                break
            return li
        text = re.sub(r'<li><span class="tag (?:passed|pass)">Passed</span>.*?</li>', item, text, flags=re.S)

    if name == "simple-view/index.html":
        mapping = {}
        for rid, v in notes.items():
            mapping[rid] = rid
            mapping[v["scoring_id"]] = rid
        def simple(m):
            ident = html.unescape(m.group(1))
            li = m.group(0)
            if ident in mapping:
                rid = mapping[ident]
                p = li.find("</b>")
                if p >= 0:
                    return li[:p + 4] + span(rid, notes, inline=True) + li[p + 4:]
            return li
        text = re.sub(r'<li id="([^"]+)">.*?</li>', simple, text, flags=re.S)

    if name == "plain-english.html":
        def ten(m):
            li = m.group(0)
            plain = html.unescape(re.sub(r"<[^>]+>", " ", li))
            # Insert beside the promise id only when that promise itself is listed.
            for rid in notes:
                mm = re.match(r"\s*(?:<[^>]+>\s*)*" + re.escape(E(rid)) + r"(?![\w/-])", re.sub(r"^<li[^>]*>", "", li))
                if mm:
                    return li[:-5] + span(rid, notes) + "</li>"
            return li
        text = re.sub(r"<li[^>]*>.*?</li>", ten, text, flags=re.S)

    if name in ("scored.html", "plain-english.html") and notes:
        block = listing()
        if name == "scored.html":
            m = re.search(r"<p>The [0-9]+ most recent results, newest first:", text)
            pos = m.start() if m else -1
        else:
            pos = text.find("<h2>Ten to watch</h2>")
        if pos < 0:
            pos = text.find("Built 20")
            if pos >= 0:
                pos = text.rfind("<p", 0, pos)
        if pos < 0:
            raise rc.Fail(name + ": no anchor for earlier-evidence notes")
        text = text[:pos] + block + text[pos:]
    return text


def refresh(root, today, dry=False, check=False):
    root = Path(root)
    notes = collect(root, today)
    changed = []
    for name in PAGES:
        p = root / name
        if not p.is_file():
            continue
        old = p.read_text(encoding="utf-8")
        new = apply(name, old, notes)
        if new != old:
            changed.append(name)
            if not dry and not check:
                p.write_text(new, encoding="utf-8")
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", required=True)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    changed = refresh(a.root, a.today[:10], check=a.check)
    if a.check and changed:
        print("EARLIER-EVIDENCE NOTES MISSING OR STALE: " + ", ".join(changed))
        return 1
    print("EARLIER-EVIDENCE NOTES OK" + (": updated " + ", ".join(changed) if changed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
