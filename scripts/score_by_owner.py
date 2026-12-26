#!/usr/bin/env python3
"""Score by owner on scored.html, computed from data/entries.csv only
(Barry go t5823u, GO-1242, 24 December 2026). Display only: never writes entries.csv.

Uses the same promise states as the front page (tools/check_public_page_counts.py
count_states) and groups each promise by normalized owner/department/government.
Every promise is counted exactly once so the total matches All sections.
The block sits between <!-- SCORE-BY-OWNER --> and <!-- /SCORE-BY-OWNER -->,
immediately after <!-- /SCORE-BY-SECTION -->. Idempotent.

  python3 scripts/score_by_owner.py [--root DIR] [--today YYYY-MM-DD] [--write]
"""
from __future__ import annotations

import argparse, re, sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, "/workspace/sovereign-realism/tools")
import check_public_page_counts as counts  # noqa: E402

START, END = "<!-- SCORE-BY-OWNER -->", "<!-- /SCORE-BY-OWNER -->"

# (Display label, regex patterns matched in order against owner cell, query term for index.html?q=)
OWNER_RULES = [
    ("PMO, Privy Council and Cabinet", [
        r"\bPMO\b", r"Prime Minister", r"Privy Council", r"Governor in Council",
        r"Cabinet", r"Major Projects Office", r"NPMO", r"^Government of Canada$",
        r"Intergovernmental Affairs", r"All three levels of government",
    ], "PMO"),
    ("Finance Canada and CRA", [
        r"Finance", r"\bCRA\b", r"Canada Revenue", r"OSFI", r"CMHC", r"Bank of Canada",
    ], "Finance"),
    ("Parliament, House and Senate", [
        r"\bParliament\b", r"House of Commons", r"Government House Leader",
        r"\bSenate\b", r"special committee", r"Legislative Committee", r"\bCC39\b",
    ], "Parliament"),
    ("Global Affairs and Trade", [
        r"Global Affairs", r"\bGAC\b", r"International Trade", r"Foreign Affairs", r"\bEICS\b",
    ], "Global Affairs"),
    ("National Defence and NORAD", [
        r"National Defence", r"\bDND\b", r"\bDCC\b", r"Canadian Armed Forces",
        r"NORAD", r"Defence Construction",
    ], "Defence"),
    ("Environment and Climate (ECCC)", [
        r"Environment and Climate", r"\bECCC\b", r"Climate Change", r"\bIAAC\b", r"Impact Assessment",
    ], "Environment"),
    ("Energy and Natural Resources (NRCan)", [
        r"Natural Resources", r"\bNRCan\b", r"\bCER\b", r"Canada Energy Regulator",
        r"\bNWMO\b", r"Energy and Natural",
    ], "Natural Resources"),
    ("Transport and Infrastructure", [
        r"Transport Canada", r"Minister of Transport", r"Infrastructure",
        r"Housing, Infrastructure", r"Port of",
    ], "Transport"),
    ("Immigration and Border (IRCC, CBSA)", [
        r"Immigration", r"\bIRCC\b", r"Citizenship", r"Border Services", r"\bCBSA\b",
    ], "Immigration"),
    ("Justice, Public Safety and Courts", [
        r"Justice Canada", r"Attorneys? General of Canada", r"Public Safety",
        r"\bRCMP\b", r"\bCSIS\b", r"Foreign Influence", r"\bSCC\b",
        r"Supreme Court", r"Federal Court",
    ], "Justice"),
    ("Treasury Board, PSPC, ISED and Federal Agencies", [
        r"Treasury Board", r"Public Services and Procurement", r"\bPSPC\b",
        r"Innovation, Science", r"\bISED\b", r"\bESDC\b", r"Employment and Social",
        r"Health Canada", r"Heritage", r"\bCRTC\b", r"Competition Bureau",
        r"Statistics Canada", r"Indigenous Services", r"Crown-Indigenous",
        r"Internal Trade", r"Fisheries and Oceans", r"Minister of Fisheries", r"\bDFO\b",
    ], "Treasury Board"),
    ("Alberta", [r"\bAlberta\b", r"\bAER\b"], "Alberta"),
    ("British Columbia", [
        r"British Columbia", r"\bBC\b", r"B\.C\.", r"Cowichan", r"Gitxaala",
    ], "British Columbia"),
    ("Ontario and Other Provinces", [
        r"\bOntario\b", r"\bQuebec\b", r"Québec", r"Saskatchewan", r"Manitoba",
        r"Nova Scotia", r"New Brunswick", r"Newfoundland", r"\bGNWT\b",
        r"Yukon", r"Nunavut", r"Provinces",
    ], "Ontario"),
    ("United States", [
        r"United States", r"\bU\.S\.\b", r"\bUS Administration\b", r"\bUSTR\b",
        r"White House", r"Pentagon", r"OFAC", r"\bCBP\b", r"\bDoD\b",
        r"\bDHS\b", r"Congress",
    ], "United States"),
    ("European Union and UK", [
        r"European Union", r"European Commission", r"European Council", r"\bEU\b",
        r"United Kingdom", r"\bUK\b", r"His Majesty", r"HM Treasury",
        r"Westminster", r"\bOfcom\b", r"Department of Health and Social Care",
        r"OLG Hamburg", r"Germany", r"France",
    ], "European"),
    ("China, Indo-Pacific and Other Foreign States", [
        r"\bChina\b", r"\bPRC\b", r"\bMOFCOM\b", r"Beijing", r"India",
        r"Saudi", r"Iran", r"Russia", r"Israel", r"Taiwan", r"Japan",
        r"Korea", r"Mexico", r"Venezuela", r"PDVSA",
    ], "China"),
    ("International Bodies (UN, WHO, IPCC, NATO, WTO)", [
        r"\bWHO\b", r"\bIPCC\b", r"\bNATO\b", r"\bWTO\b", r"\bUN\b",
        r"United Nations", r"\bIMF\b", r"\bOECD\b", r"\bIAEA\b",
        r"\bG7\b", r"\bG20\b",
    ], "WHO"),
    ("This Desk (Sovereign Realism)", [
        r"Barry", r"Desk \(", r"Sovereign Realism", r"Citizen Held",
    ], "Barry"),
    ("Industry, Markets and Proponents", [
        r"\bMarket\b", r"Merck", r"Moderna", r"Irving", r"Pathways", r"Enbridge",
        r"TC Energy", r"Trans Mountain", r"Stellantis", r"Volkswagen", r"Northvolt",
        r"Air Canada", r"OpenAI", r"Anthropic", r"Google", r"Meta", r"Telesat",
        r"\bLNG\b", r"proponents", r"Sherritt", r"Teck", r"Cameco", r"Corporation",
    ], "Market"),
]

COMPILED = [(lab, [re.compile(p, re.I) for p in pats], q) for lab, pats, q in OWNER_RULES]
OTHER_LABEL = "Other and joint owners"


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def classify_owner(owner: str) -> str:
    """Group by the primary owner: the earliest named department, government or body.

    Rule order breaks a tie at the same start position. Word boundaries keep
    Ofcom from matching inside MOFCOM.
    """
    o = (owner or "").strip()
    best = None
    for i, (lab, rxs, _) in enumerate(COMPILED):
        for rx in rxs:
            m = rx.search(o)
            if not m:
                continue
            key = (m.start(), i)
            if best is None or key < best[0]:
                best = (key, lab)
    return best[1] if best else OTHER_LABEL


def query_for(label: str) -> str:
    for lab, _, q in COMPILED:
        if lab == label:
            return q
    return ""


def table(rows, today):
    c = counts.count_states(rows, today)
    by = {r["id"]: r for r in rows}
    tab = defaultdict(Counter)
    for rid, st in c["state"].items():
        grp = classify_owner(by[rid].get("owner", ""))
        tab[grp][st] += 1

    # Order: named groups sorted by total promises descending (then scored desc, name asc); Other last
    ordered = sorted(
        [g for g in tab if g != OTHER_LABEL],
        key=lambda g: (-sum(tab[g].values()), -(tab[g]["PASS"] + tab[g]["FAILED"]), g),
    )
    if OTHER_LABEL in tab:
        ordered.append(OTHER_LABEL)

    body = []
    tot = Counter()
    for g in ordered:
        cnts = tab[g]
        tot.update(cnts)
        n = sum(cnts.values())
        p = cnts["PASS"]
        f = cnts["FAILED"]
        live = cnts["Open"] + cnts["Due"]
        rec = cnts["Recorded"]
        rate = ("%d per cent" % round(100 * p / (p + f))) if (p + f) else "Not yet scored"
        q = query_for(g)
        href = ("index.html?q=%s" % quote(q)) if q else "index.html#entries"
        body.append(
            '<tr><td><a class="owner-link" href="%s">%s</a></td>'
            '<td>%d</td><td>%d</td><td>%s</td><td>%d</td><td>%d</td><td>%d</td></tr>'
            % (esc(href), esc(g), p, f, esc(rate), live, rec, n)
        )

    tp, tf = tot["PASS"], tot["FAILED"]
    tlive = tot["Open"] + tot["Due"]
    trec = tot["Recorded"]
    tall = sum(tot.values())
    trate = ("%d per cent" % round(100 * tp / (tp + tf))) if (tp + tf) else "Not yet scored"
    body.append(
        '<tr><td><b>All owners</b></td><td><b>%d</b></td><td><b>%d</b></td>'
        '<td><b>%s</b></td><td><b>%d</b></td><td><b>%d</b></td><td><b>%d</b></td></tr>'
        % (tp, tf, esc(trate), tlive, trec, tall)
    )

    html = (
        START + '<section id="score-by-owner">' + chr(10)
        + "<h2>Score by owner, as at %s</h2>" % esc(counts.long_date(today)) + chr(10)
        + '<p>Who answers for each promise. Every promise in <a href="data/entries.csv">data/entries.csv</a> '
          "is grouped once under the department, government or body named in its owner column. "
          "Click any owner to filter the full register to its rows. Pass rate is calculated on scored pass/fail promises only.</p>" + chr(10)
        + '<div style="overflow-x:auto"><table class="plain"><thead><tr>'
          "<th>Owner</th><th>Passed</th><th>Failed</th><th>Pass rate</th><th>Live</th><th>Recorded</th><th>Promises</th>"
          "</tr></thead><tbody>"
        + "".join(body) + "</tbody></table></div>" + chr(10)
        + '<p class="small">Live counts open promises plus promises past their date and not yet scored. '
          'Joint-owner entries are counted once under their lead owner so totals match the section table above.</p>' + chr(10)
        + "</section>" + END + chr(10)
    )
    return html, tab, tot, ordered


def apply(text, block):
    if START in text:
        a, b = text.index(START), text.index(END) + len(END)
        if text[b:b + 1] == chr(10):
            b += 1
        return text[:a] + block + text[b:]
    anchor = "<!-- /SCORE-BY-SECTION -->"
    if text.count(anchor) != 1:
        raise SystemExit("score_by_owner: <!-- /SCORE-BY-SECTION --> anchor not found once on scored.html")
    pos = text.index(anchor) + len(anchor)
    if text[pos:pos + 1] == chr(10):
        pos += 1
    return text[:pos] + block + text[pos:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--today", default=None)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    today = a.today or counts.desk_today()
    rows = counts.read_csv(root / "data" / "entries.csv")
    block, _, tot, ordered = table(rows, today)
    p = root / "scored.html"
    old = p.read_text(encoding="utf-8")
    new = apply(old, block)
    if a.write and new != old:
        p.write_text(new, encoding="utf-8")
    print("SCORE BY OWNER %s: %d groups, %d promises (PASS %d, FAILED %d)" % (
        "WROTE" if a.write and new != old else "DRY" if not a.write else "UNCHANGED",
        len(ordered), sum(tot.values()), tot["PASS"], tot["FAILED"],
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
