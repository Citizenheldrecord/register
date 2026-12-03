"""Shared helpers for prevention checks (Barry go t2909u)."""
from __future__ import annotations
import csv, os, re, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Host classes: match on hostname, never substring (fixes rtx.com / x.com).
PRIMARY_SUFFIXES = (
    ".gc.ca", ".canada.ca", ".gov", ".gov.uk", ".gov.au", ".europa.eu",
    ".parl.ca", ".ourcommons.ca", ".justice.gc.ca", ".laws-lois.justice.gc.ca",
    ".federalregister.gov", ".whitehouse.gov", ".defense.gov", ".war.gov",
    ".un.org", ".who.int", ".oecd.org", ".imf.org", ".worldbank.org",
    ".statcan.gc.ca", ".bankofcanada.ca", ".gazette.gc.ca",
)
COURT_SUFFIXES = (".fct-cf.ca", ".scc-csc.ca", ".courts.", ".tribunal.")
PRESS_HOSTS = {
    "devdiscourse.com", "reuters.com", "bloomberg.com", "ft.com", "wsj.com",
    "theglobeandmail.com", "nationalpost.com", "cbc.ca", "globalnews.ca",
    "politico.com", "axios.com", "apnews.com", "northernbeat.ca",
    "fraservalleytoday.ca", "morningstar.com", "nationalobserver.com",
    "dailyhive.com", "theguardian.com", "nytimes.com", "washingtonpost.com",
}
LEAD_HOSTS = PRESS_HOSTS | {
    "x.com", "twitter.com", "substack.com", "barryesharp.substack.com",
    "threads.net", "threads.com", "facebook.com", "linkedin.com",
    "chatgpt.com", "chat.openai.com", "claude.ai", "gemini.google.com",
    "perplexity.ai", "copilot.microsoft.com",
}
COMPANY_HINTS = (".com", ".io", ".ai")  # narrowed by not-primary


def host_of(url: str) -> str:
    try:
        h = urllib.parse.urlparse(url).hostname or ""
    except Exception:
        return ""
    return h.lower().removeprefix("www.")


_STOP_TOKENS = ("the", "and", "for", "minister", "ministry", "department")
_OWN_ANN_YES = re.compile(r"^(yes|true|y)\b", re.I)
_COMPANY_FIELD = re.compile(r"^[-*]?\s*Company the source belongs to:\s*(.+)$", re.M)
_OWN_ANN_FIELD = re.compile(r"^[-*]?\s*Company'?s own announcement:\s*(.+)$", re.M)


def tokens_match_host(name: str, host: str) -> bool:
    """True when a 3+ character name token (not a stop word) appears in the host, flattened."""
    if not name or not host:
        return False
    hflat = re.sub(r"[^a-z0-9]", "", host.lower())
    tokens = [t for t in re.findall(r"[a-z0-9]{3,}", name.lower()) if t not in _STOP_TOKENS]
    return any(tok in hflat for tok in tokens)


def parse_company_announcement(text: str) -> tuple[str, bool]:
    """Return (company the source belongs to, claim is that company's own announcement).

    Both facts must be recorded in the sources record (Barry go t3972s19484). own_announcement
    is True only for an explicit yes/true/y on "Company's own announcement".
    """
    cm = _COMPANY_FIELD.search(text or "")
    om = _OWN_ANN_FIELD.search(text or "")
    company = cm.group(1).strip() if cm else ""
    own = bool(om and _OWN_ANN_YES.search(om.group(1).strip()))
    return company, own


def is_press_or_lead_host(host: str) -> bool:
    """x.com, other lead hosts, and press hosts stay leads (Barry go t3972s19484)."""
    if not host:
        return False
    h = host.lower().removeprefix("www.")
    return h in LEAD_HOSTS or h in PRESS_HOSTS or h.endswith(".substack.com")


def classify_host(host: str, owner: str = "", url: str = "", company: str = "",
                  own_announcement: bool = False) -> str:
    """Return primary | court | company | lead | unknown. Match on host, not substring.

    A company's own release on its own domain is company even when the row owner is
    someone else, such as a minister, but only when own_announcement is True and the
    company name tokens match the host (Barry go t3972s19484). x.com and press hosts
    stay leads.
    """
    if not host:
        return "unknown"
    own_l = (owner or "").lower()
    url_l = (url or "").lower()
    # Desk / register holder primary: owner's own github/codeberg/desk path
    if ("desk" in own_l or "barry sharp" in own_l or "barry e. sharp" in own_l) and (
        "github.com/citizenheldrecord" in url_l
        or "codeberg.org/citizen-held-record" in url_l
        or host in ("github.com", "codeberg.org")
    ):
        return "company"
    if is_press_or_lead_host(host):
        # Substack is lead unless it is the row owner's own publication and owner is desk
        if host.endswith("substack.com") and ("desk" in own_l or "barry sharp" in own_l or "barry e. sharp" in own_l) and "barryesharp" in host:
            return "company"
        return "lead"
    if any(host.endswith(s) or (s.strip(".") and s.strip(".") in host) for s in COURT_SUFFIXES):
        return "court"
    if any(host.endswith(s) for s in PRIMARY_SUFFIXES) or host.endswith(".gc.ca") or host.endswith(".canada.ca"):
        return "primary"
    # company's own release on its own domain, even if the row owner is someone else
    if own_announcement and tokens_match_host(company, host):
        return "company"
    # company: holder primary only when host relates to owner (token match, not x-in-rtx)
    if tokens_match_host(owner, host):
        return "company"
    # bare company domains without owner or own-announcement match stay lead for sole-support purposes
    if any(host.endswith(s) for s in (".com", ".io", ".ai", ".net", ".org")):
        return "lead"
    return "unknown"


def norm_quote(s: str) -> str:
    s = s or ""
    s = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", s)
    s = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&quot;", '"'), ("&#39;", "'"),
                 ("&rsquo;", "'"), ("&lsquo;", "'"), ("&rdquo;", '"'), ("&ldquo;", '"')):
        s = s.replace(a, b)
    s = re.sub(r"&\w+;", " ", s)
    s = re.sub(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]", "", s)
    s = s.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    s = s.replace("–", "-").replace("—", "-").replace(" ", " ")
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def extract_exact_line(field: str) -> str:
    """Return only the verbatim quoted text from an Exact supporting line field.
    Desk commentary after the closing quotes is not part of the quote test (Barry t3161u)."""
    field = (field or "").strip()
    if not field:
        return ""
    m = re.search(r'"([^"]+)"', field)
    if m:
        return m.group(1).strip()
    m = re.search(r"'([^']+)'", field)
    if m:
        return m.group(1).strip()
    return field.strip().strip('"').strip("'")


def quote_check_signature(rec: dict) -> list[tuple[str, str]]:
    """Quoted exact lines paired with primary URLs that the quote test uses (full support only)."""
    out = []
    for b in rec.get("blocks") or []:
        q = (b.get("exact_line") or "").strip()
        u = (b.get("url") or "").strip()
        if q and u and "full" in (b.get("supports") or "").lower():
            out.append((q, u))
    return out


def parse_sources_record(text: str) -> dict:
    status_m = re.search(r"^Status:\s*(.+)$", text, re.M)
    status = status_m.group(1).strip() if status_m else ""
    blocks = []
    parts = re.split(r"\n## Source \d+", text)
    for part in parts[1:]:
        url_m = re.search(r"Primary URL:\s*(\S+)", part)
        sup_m = re.search(r"Supports:\s*(.+)$", part, re.M)
        line_m = re.search(r"Exact supporting line[^:]*:\s*(.*)$", part, re.M)
        wb_m = re.search(r"Wayback snapshot URL:\s*(.+)$", part, re.M)
        company, own_ann = parse_company_announcement(part)
        blocks.append({
            "url": (url_m.group(1).strip() if url_m else ""),
            "supports": (sup_m.group(1).strip() if sup_m else ""),
            "exact_line": extract_exact_line(line_m.group(1) if line_m else ""),
            "wayback": (wb_m.group(1).strip() if wb_m else ""),
            "company": company,
            "own_announcement": own_ann,
        })
    return {"status": status, "blocks": blocks, "text": text}


def load_entries(path: Path | None = None):
    path = path or (ROOT / "data/entries.csv")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_display_groups(path: Path | None = None) -> dict[str, str]:
    """Last line wins (matches build_register)."""
    path = path or (ROOT / "data/display-groups.csv")
    out = {}
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["id"]] = r["display_group"]
    return out


def sources_path(row_id: str) -> Path:
    return ROOT / "sources" / f"{row_id}.md"
