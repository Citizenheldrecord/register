#!/usr/bin/env python3
"""verify_source_archive: check a Citizen Held Record source copy yourself (AS-347, Barry go t4571u).

  python3 verify_source_archive.py <folder> [--manifest-sha256 HEX]

Needs only Python 3 and the openssl command line tool. It trusts nothing the desk says:
  1. Every file listed in SHA256SUMS.txt is re-hashed and must match its line. A missing or changed file fails.
  2. Every RFC 3161 timestamp token (SHA256SUMS.txt.<tsa>.tsr) is checked with "openssl ts -verify" against
     SHA256SUMS.txt and the TSA certificates in tsa-certs/. At least one must verify, and any token that is
     listed in tsa.json or present in the folder and does not verify fails the check.
  3. With --manifest-sha256 (for example the value in data/source-archive.csv) the manifest's own hash must match.
It prints the signed time from each token and the SHA-256 fingerprint of each certificate it trusted, so you
can compare those fingerprints with the ones the TSA publishes (freetsa.org/files, Sectigo, DigiCert).
Exit 0 only when every check passes; 1 otherwise.
"""
import argparse, glob, hashlib, json, os, re, subprocess, sys

MANIFEST = "SHA256SUMS.txt"
LINE = re.compile(r"^([0-9a-f]{64})  ([A-Za-z0-9._-]+)$")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def fingerprint(path):
    rc, out = run(["openssl", "x509", "-in", path, "-noout", "-fingerprint", "-sha256"])
    return out.strip().split("=", 1)[-1] if rc == 0 else "unreadable"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--manifest-sha256", default="")
    a = ap.parse_args(argv)
    d, fails = a.folder, []
    man = os.path.join(d, MANIFEST)
    if not os.path.isfile(man):
        print("FAIL: no %s in %s" % (MANIFEST, d)); return 1

    msha = sha256_file(man)
    print("manifest %s sha256 %s" % (MANIFEST, msha))
    if a.manifest_sha256 and a.manifest_sha256.lower() != msha:
        fails.append("manifest sha256 is %s, expected %s" % (msha, a.manifest_sha256.lower()))

    listed = 0
    for n, raw in enumerate(open(man, encoding="utf-8").read().splitlines(), 1):
        if not raw.strip():
            continue
        m = LINE.match(raw)
        if not m:
            fails.append("manifest line %d is not '<sha256>  <file name>': %r" % (n, raw[:80])); continue
        want, name = m.groups()
        p = os.path.join(d, name)
        listed += 1
        if not os.path.isfile(p):
            fails.append("%s is listed but missing" % name); continue
        got = sha256_file(p)
        if got != want:
            fails.append("%s changed: sha256 %s, manifest says %s" % (name, got, want))
        else:
            print("  OK %s %s" % (want, name))
    if listed == 0:
        fails.append("manifest lists no files")

    entries = []
    tj = os.path.join(d, "tsa.json")
    if os.path.isfile(tj):
        try:
            entries = json.load(open(tj)).get("tokens", [])
        except ValueError:
            fails.append("tsa.json is not valid JSON")
    named = {e.get("token") for e in entries}
    for tsr in sorted(glob.glob(os.path.join(d, MANIFEST + ".*.tsr"))):
        if os.path.basename(tsr) not in named:
            entries.append({"tsa": os.path.basename(tsr).split(".")[-2], "token": os.path.basename(tsr), "cafile": "", "untrusted": ""})

    verified = 0
    for e in entries:
        tok = os.path.join(d, e.get("token", ""))
        if not os.path.isfile(tok):
            fails.append("timestamp token %s is listed in tsa.json but missing" % e.get("token")); continue
        cas = [os.path.join(d, e["cafile"])] if e.get("cafile") else sorted(glob.glob(os.path.join(d, "tsa-certs", "*")))
        ok, why = False, "no certificate in tsa-certs/"
        for ca in cas:
            if not os.path.isfile(ca):
                why = "certificate %s missing" % os.path.relpath(ca, d); continue
            cmd = ["openssl", "ts", "-verify", "-data", man, "-in", tok, "-CAfile", ca]
            if e.get("untrusted") and os.path.isfile(os.path.join(d, e["untrusted"])):
                cmd += ["-untrusted", os.path.join(d, e["untrusted"])]
            rc, out = run(cmd)
            if rc == 0 and "Verification: OK" in out:
                ok = True
                _, txt = run(["openssl", "ts", "-reply", "-in", tok, "-text"])
                t = re.search(r"^Time stamp: (.+)$", txt, re.M)
                tsa = re.search(r"^TSA: (.+)$", txt, re.M)
                print("  TOKEN OK %s: signed time %s; TSA %s; trusted cert %s sha256 %s" % (
                    e.get("token"), t.group(1).strip() if t else "?", tsa.group(1).strip() if tsa else "?",
                    os.path.relpath(ca, d), fingerprint(ca)))
                break
            why = (out.strip().splitlines() or ["rc=%s" % rc])[-1]
        if ok:
            verified += 1
        else:
            fails.append("timestamp token %s does not verify against %s (%s)" % (e.get("token"), MANIFEST, why))
    if verified == 0:
        fails.append("no timestamp token verified (at least one is required)")

    if fails:
        for f in fails:
            print("FAIL: " + f)
        print("VERIFY FAILED %s (%d problem%s)" % (d, len(fails), "" if len(fails) == 1 else "s"))
        return 1
    print("VERIFY OK %s: %d files match, %d timestamp token%s verified" % (d, listed, verified, "" if verified == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
