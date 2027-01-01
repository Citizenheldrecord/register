#!/usr/bin/env bash
# Pipeline tests. Each runs on a scratch copy of the repository; the real files are never touched.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); D=$(ls "$ROOT"/public-live-rows-*.csv | sed -E "s/.*public-live-rows-(.+)\.csv/\1/" | sort | tail -1); fails=0
# 28 Oct 2026: every scratch copy goes under one parent folder that is removed on exit (Barry go), so /tmp never fills up again.
_TP=$(mktemp -d); export TMPDIR="$_TP"; trap 'cd /; rm -rf "$_TP"' EXIT
fresh(){ [ -n "${W:-}" ] && cd / && rm -rf "$W"; W=$(mktemp -d); cp -r "$ROOT"/. "$W"/; rm -rf "$W/local"; mkdir -p "$W/local"; cp "$ROOT/local/published-files.txt" "$W/local/" 2>/dev/null; cd "$W"; }   # 27 Oct 2026: keep the published-files list (guardrail 1)
ok(){ echo "  PASS $1"; }; bad(){ echo "  FAIL $1"; fails=$((fails+1)); }
expect_fail(){ local name=$1; shift; if "$@" >/tmp/pl.out 2>&1; then bad "$name (build should have failed)"; else grep -q "$PATTERN" /tmp/pl.out && ok "$name: $(grep -m1 "$PATTERN" /tmp/pl.out | cut -c1-110)" || { bad "$name (wrong reason)"; cat /tmp/pl.out; }; fi; }
build(){ python3 scripts/build_row_method.py >/dev/null; python3 scripts/build_register.py --date ${1:-$D}; }  # METHOD-ROWFILE: keep row-method.csv in cover after synthetic appends (t2731u/t2886u)
# Scratch update id for builds in tests: must sort after every real update, so the latest real manifest is the one checked.
# 25 Oct 2026: the letter z on the latest update date, so the overdue guard counts as at a real date.
SCRATCH=${D:0:10}z
# Tests 7 to 14 move the clock forward to score synthetic rows; the overdue guard is tested on its own in test 17.
export REGISTER_OVERDUE=warn
# 28 Oct 2026 (Barry go pt2242u): the sources gate (27 Oct) blocks any row without a record (record-before-entry) and any
# real forward row whose scoring date has passed unscored. Fixtures that append synthetic rows, or move the clock
# forward, now satisfy the gate the way the desk does: a record for each synthetic row, and real rows due by the
# fixture date scored in the scratch copy. The gate itself is unchanged.
fixture_record(){ sed -e "s/^# SOURCES RECORD: .*/# SOURCES RECORD: $1/" -e "s/^- Row ID: .*/- Row ID: $1/" sources/FIR1.md > "sources/$1.md"; }
# Synthetic LIVE promise with no FAILED companion, added only to the scratch copy. The real register is never written.
# FIR1 now has a staged scored companion, so it is no longer a valid unscored-promise fixture.
unscored_promise(){
  python3 - <<'PYUP'
import csv
ep = "data/entries.csv"
with open(ep, encoding="utf-8", newline="") as fh:
    rdr = csv.DictReader(fh)
    cols = rdr.fieldnames
    template = next(rdr)
syn = {c: template.get(c, "") for c in cols}
syn.update({
    "section": "WATCH",
    "sort_date": "2027-06-30",
    "scoring_date": "30 Jun 2027",
    "id": "PIPE-TEST-UNSCORED-PROMISE",
    "test": "PASS: fixture only. FAILED: fixture only.",
    "owner": "fixture",
    "date_source": "DESK-SET: synthetic fixture for tests/test_pipeline.sh; not a register row",
    "status": "LIVE",
    "measure": "OPEN",
    "money": "OPEN",
    "funding": "OPEN",
    "argument": "OPEN",
    "cost_to_date": "OPEN until scoring date 30 Jun 2027",
    "supersedes_id": "",
    "supersedes_hash": "",
    "hype_score": "OPEN",
    "means_score": "OPEN",
    "cost_score": "OPEN",
    "follows_id": "",
})
with open(ep, "a", encoding="utf-8", newline="") as fh:
    csv.DictWriter(fh, fieldnames=cols, lineterminator="\r\n").writerow(syn)
open("data/display-groups.csv", "a", encoding="utf-8").write("PIPE-TEST-UNSCORED-PROMISE,also_watched,fixture: synthetic unscored promise for tests/test_pipeline.sh\n")
print("added PIPE-TEST-UNSCORED-PROMISE")
PYUP
  fixture_record PIPE-TEST-UNSCORED-PROMISE
}
score_due(){ local fwd=$1 id; for id in $(python3 scripts/check_sources.py --staging . --allowlist data/sources-gate-allowlist.csv --audit-date "$fwd" 2>/dev/null | sed -n -E 's/^GATE BLOCK ([^ ]+) .*SCORING DATE PASSED.*/\1/p; s/^FORWARD EXPIRED ([^ ]+) .*/\1/p' | sort -u); do
  python3 scripts/add_entry.py score --supersedes "$id" --result PASS --scored-on "$fwd" --evidence https://example.org/fixture --cost-to-date "FAILED: fixture; no public figure" --hype OPEN --means OPEN --cost FAILED >/dev/null || echo "fixture score failed for $id"
  fixture_record "$id-SCORED-${fwd//-/}"; done; }

echo "1. full build reproduces the current update ($D) byte for byte; first 18 Oct files untouched"
fresh; T=$(mktemp -d); REGISTER_OVERDUE=strict python3 scripts/build_register.py --date $D --out-dir $T >/dev/null || bad "build"
[ "$(sha256sum "$ROOT/public-live-rows-2026-10-18.csv" | cut -c1-64)" = a640b60b737d8e2688588fb8e6230b9af2fa7f7291ad305104c209ed0a357624 ] && ok "18 Oct CSV still a640b60b..." || bad "18 Oct CSV changed"
for f in README.md index.html public-live-rows-$D.csv public-live-rows-$D.csv.sha256 public-live-rows-$D.json manifest/entry-hashes-v2-$D.csv manifest/entry-hashes-v2-$D.csv.sha256; do
  cmp -s "$ROOT/$f" "$T/$f" && ok "identical $f" || bad "differs $f"; done

echo "2. an edited prior entry fails"
fresh; python3 - <<'PY'
p='data/entries.csv'; s=open(p,encoding='utf-8',newline='').read(); s=s.replace('records filed by 20 Oct','records filed by 21 Oct',1); open(p,'w',encoding='utf-8',newline='').write(s)
PY
PATTERN="CHANGED GX1b" expect_fail "edit caught" build $SCRATCH

echo "3. a vanished entry fails"
fresh; python3 - <<'PY'
p='data/entries.csv'; L=open(p,encoding='utf-8',newline='').read().split('\r\n'); open(p,'w',encoding='utf-8',newline='').write('\r\n'.join(L[:1]+L[2:]))
PY
PATTERN="VANISHED GX1b" expect_fail "deletion caught" build $SCRATCH

echo "4. missing owner fails"
fresh; python3 - <<'PY'
import csv,io
p='data/entries.csv'; r=list(csv.DictReader(open(p,encoding='utf-8',newline=''))); h=list(r[0]); r.append(dict(r[0],id='NEW1',owner='',supersedes_id='',supersedes_hash=''))
b=io.StringIO(); w=csv.DictWriter(b,fieldnames=h); w.writeheader(); w.writerows(r); open(p,'w',encoding='utf-8',newline='').write(b.getvalue())
PY
PATTERN="owner is empty" expect_fail "missing owner caught" build $SCRATCH

echo "5. curly quote and em dash fail house grammar"
fresh; python3 scripts/add_entry.py --dry-run commit --id GRAM1 --section DESK --scoring-date "30 Nov 2026" --test "PASS: it works. FAILED: it does not" --owner "Barry E. Sharp" --date-source "DESK-SET: test" >/dev/null || bad "valid dry run"
PATTERN="house grammar" expect_fail "em dash caught" python3 scripts/add_entry.py commit --id GRAM1 --section DESK --scoring-date "30 Nov 2026" --test "PASS: it works — FAILED: it does not" --owner "Barry" --date-source "DESK-SET: test"
PATTERN="house grammar" expect_fail "curly quote in page caught" bash -c "sed -i 's/The page is dull on purpose/The page’s dull on purpose/' README.md && python3 scripts/build_register.py --date 2026-10-19"

echo "6. a mismatched printed checksum fails verify"
fresh; sed -i -E 's/<span id="printed">[0-9a-f]{64}/<span id="printed">0000000000000000000000000000000000000000000000000000000000000000/' index.html
PATTERN="index.html printed" expect_fail "printed mismatch caught" python3 scripts/build_register.py --verify

echo "7. scoring is a new entry; rules enforced; prior untouched; page shows the original as closed"
fresh
# 31 Oct 2026: fixture moved from AI1 to AI3, because AI1 was really scored (AI1-SCORED-20261031); builds use the scratch id because 2026-10-31 is published.
PATTERN="never OPEN" expect_fail "OPEN cost on scoring day refused" python3 scripts/add_entry.py score --supersedes AI3 --result PASS --scored-on 2026-10-31 --evidence https://example.org/x --cost-to-date "OPEN" --hype OPEN --means OPEN --cost FAILED
PATTERN="blocking layer" expect_fail "FAILED without layer refused" python3 scripts/add_entry.py score --supersedes AI3 --result FAILED --scored-on 2026-10-31 --evidence https://example.org/x --cost-to-date "FAILED: no public figure; held by Anthropic" --hype OPEN --means OPEN --cost FAILED
PATTERN="MATCHED, MIXED, FAILED or OPEN" expect_fail "bad sub-score refused" python3 scripts/add_entry.py score --supersedes AI3 --result PASS --scored-on 2026-10-31 --evidence https://example.org/x --cost-to-date "FAILED: held by Anthropic" --hype GOOD --means OPEN --cost FAILED
before=$(python3 scripts/hash_entries.py data/entries.csv --show AI3 | sha256sum)
python3 scripts/add_entry.py score --supersedes AI3 --result PASS --scored-on 2026-10-31 --evidence https://example.org/x --cost-to-date "FAILED: no public figure; held by Anthropic" --hype OPEN --means OPEN --cost FAILED >/tmp/pl.out && ok "scoring entry appended: $(cut -c1-80 /tmp/pl.out)" || { bad "score"; cat /tmp/pl.out; }
fixture_record AI3-SCORED-20261031; score_due 2026-10-31
[ "$before" = "$(python3 scripts/hash_entries.py data/entries.csv --show AI3 | sha256sum)" ] && ok "AI3 row unchanged in the data" || bad "AI3 changed"
build $SCRATCH >/tmp/pl.out 2>&1 && ok "build after scoring: $(grep -m1 'new since' /tmp/pl.out)" || { bad "build after scoring"; cat /tmp/pl.out; }
grep -Eq "^([A-Za-z ]+ \| )?AI3 \| .* \| CLOSED: scored in AI3-SCORED-20261031 \| " README.md && ok "README shows AI3 as CLOSED: scored in AI3-SCORED-20261031" || bad "README closed display"
grep -q 'CLOSED\[r.id\]' assets/register.js && ok "page links closed rows to the scoring entry" || bad "page closed display"
python3 scripts/hash_entries.py public-live-rows-$SCRATCH.csv --check manifest/entry-hashes-v2-2026-10-18b.csv | tail -1 | grep -q ", 0 problems" && ok "all 118 prior v2 fingerprints unchanged" || bad "prior changed"
PATTERN="already has a scoring entry" expect_fail "double scoring refused" python3 scripts/add_entry.py score --supersedes AI3 --result FAILED --layer courts --scored-on 2026-11-01 --evidence https://example.org/y --cost-to-date "FAILED: held by Anthropic" --hype OPEN --means OPEN --cost FAILED

echo "7b. a changed sub-score on an existing entry fails (v2)"
fresh; python3 - <<'PY2'
import csv,io
p='data/entries.csv'; r=list(csv.DictReader(open(p,encoding='utf-8',newline=''))); h=list(r[0]); r[0]['hype_score']='MATCHED'
b=io.StringIO(); w=csv.DictWriter(b,fieldnames=h); w.writeheader(); w.writerows(r); open(p,'w',encoding='utf-8',newline='').write(b.getvalue())
PY2
PATTERN="CHANGED GX1b" expect_fail "sub-score edit caught" build $SCRATCH

echo "8. a resolved entry without cost to date or sub-scores fails the build"
fresh; python3 - <<'PY'
import csv,io
p='data/entries.csv'; r=list(csv.DictReader(open(p,encoding='utf-8',newline=''))); h=list(r[0])
r.append(dict(r[0],id='BAD-SCORE',sort_date='2026-10-25',status='SCORED 25 Oct 2026: PASS',cost_to_date='OPEN until scoring date 20 Oct 2026'))
b=io.StringIO(); w=csv.DictWriter(b,fieldnames=h); w.writeheader(); w.writerows(r); open(p,'w',encoding='utf-8',newline='').write(b.getvalue())
PY
PATTERN="needs cost to date" expect_fail "resolved without cost caught" build $SCRATCH

echo "9. redate appends a new entry citing the old fingerprint"
fresh; unscored_promise; python3 scripts/add_entry.py redate --supersedes PIPE-TEST-UNSCORED-PROMISE --id PIPE-TEST-R1 --scoring-date "15 Jan 2028" --date-source "DESK-SET: test redate" >/tmp/pl.out && fixture_record PIPE-TEST-R1 && printf 'PIPE-TEST-R1,also_watched,"fixture: redate of PIPE-TEST-UNSCORED-PROMISE"\n' >> data/display-groups.csv && build $SCRATCH >/tmp/pl2.out 2>&1 && grep -q "appended PIPE-TEST-R1" /tmp/pl.out && grep -q "PIPE-TEST-R1" /tmp/pl2.out && grep -q "PIPE-TEST-UNSCORED-PROMISE" /tmp/pl2.out && ok "redate built; old PIPE-TEST-UNSCORED-PROMISE kept" || { bad "redate"; cat /tmp/pl.out /tmp/pl2.out; }


echo "10. page logic: a synthetic scored row marks its original CLOSED with a link (node, assets/lib.js)"
fresh; node -e '
const fs=require("fs");
const vm=require("vm");
const ctx={window:{}, console};
ctx.window=ctx;
vm.runInNewContext(fs.readFileSync("assets/lib.js","utf8"), ctx, {filename:"lib.js"});
const C=ctx.window.CHR;
const ROWS=[{id:"AI1",status:"LIVE"},{id:"AI1-SCORED-20261031",status:"SCORED 31 Oct 2026: PASS",supersedes_id:"AI1"},{id:"AI2",status:"LIVE"}];
const maps=C.closersOf(ROWS);
const a=C.displayStatus(ROWS[0], maps.closed, maps.replaced);
const b=C.displayStatus(ROWS[1], maps.closed, maps.replaced);
const c=C.displayStatus(ROWS[2], maps.closed, maps.replaced);
const js=fs.readFileSync("assets/register.js","utf8");
if(!js.includes("href=\"#row-") || !js.includes("CLOSED[r.id]")) throw "register.js missing closed-row permalink";
if(a!=="CLOSED: scored in AI1-SCORED-20261031") throw "original not closed: "+a;
if(b!=="SCORED 31 Oct 2026: PASS" || c.includes("CLOSED")) throw "wrong rows closed: "+b+" / "+c;
console.log(a);' >/tmp/pl.out 2>&1 && ok "original shows $(cat /tmp/pl.out); scoring row and unscored row unchanged" || { bad "page closed logic"; cat /tmp/pl.out; }
grep -q "hype_score" assets/lib.js && grep -q "hype_score" assets/register.js && ok "page table shows hype, means and cost" || bad "sub-score columns on page"
grep -q "| Cost to date | Hype | Means | Cost$" README.md && ok "README tables show hype, means and cost" || bad "README sub-score columns"

echo "12. transfer cap: a sixth open transfer entry is refused (R-2026-10-19-H)"
fresh; n=$(python3 -c "import csv;print(sum(1 for r in csv.DictReader(open('data/entries.csv',encoding='utf-8',newline='')) if r['id'].startswith('XFER-') and r['status']=='LIVE'))")
for i in $(seq $((n+1)) 5); do python3 scripts/add_entry.py commit --id XFER-TEST-$i --section CANADA --scoring-date "30 Nov 2027" --test "PASS: test. FAILED: test." --owner "Test owner" --date-source "DESK-SET: test" >/dev/null || bad "cap setup $i"; done
PATTERN="transfer cap" expect_fail "sixth open transfer entry refused" python3 scripts/add_entry.py commit --id XFER-TEST-6 --section CANADA --scoring-date "30 Nov 2027" --test "PASS: test. FAILED: test." --owner "Test owner" --date-source "DESK-SET: test"
python3 scripts/add_entry.py commit --id NOTXFER-TEST --section CANADA --scoring-date "30 Nov 2027" --test "PASS: test. FAILED: test." --owner "Test owner" --date-source "DESK-SET: test" >/dev/null && ok "non-transfer entry still allowed at the cap" || bad "non-transfer entry refused"

echo "13. next on the clock lists no CLOSED entry and carries the past-due line"
fresh; build $SCRATCH >/dev/null 2>&1; python3 - <<'PY' && ok "strip clean" || bad "strip"
import re,csv
t=open('index.html',encoding='utf-8').read(); m=re.search(r'<!-- NEXT-ON-CLOCK -->(.*?)<!-- /NEXT-ON-CLOCK -->',t,re.S); assert m
ids=re.findall(r'<tr><td>[^<]*</td><td>([^<]*)</td>',m.group(1)); assert len(ids)<=5
rows=list(csv.DictReader(open('data/entries.csv',encoding='utf-8',newline='')))
closed={r['supersedes_id'] for r in rows if r['supersedes_id']}
assert not set(ids)&closed and 'Past their scoring date' in m.group(1)
PY

echo "14. housekeeping (R-2026-10-24-A): unlogged removal fails; logged removal passes; logged edit to a protected field fails"
hk(){ python3 - "$@" <<'PY'
import csv,sys,glob
sys.path.insert(0,'scripts'); import hash_entries as he
field,new,log=sys.argv[1],sys.argv[2],sys.argv[3]=='log'
p='data/entries.csv'; rd=csv.DictReader(open(p,encoding='utf-8',newline='')); h=rd.fieldnames; rows=list(rd)
r=next(x for x in rows if x['id']=='EA-REFORM'); before=he.fingerprint(r,'chr-entry-v2'); r[field]=new
w=csv.DictWriter(open(p,'w',encoding='utf-8',newline=''),fieldnames=h,lineterminator='\r\n'); w.writeheader(); w.writerows(rows)
if log:
    open('data/housekeeping-log.csv','a',encoding='utf-8',newline='').write('2099-12-31,2099-12-31,EA-REFORM,%s,test,chr-entry-v2,%s,%s\n'%(field,before,he.fingerprint(r,'chr-entry-v2')))
PY
}
fresh; hk date_source "scoring date set by the register; first check 23 Oct 2026, Supreme Court leave decision" nolog
PATTERN="CHANGED EA-REFORM\|HOUSEKEEPING EA-REFORM: log lists it but not fingerprint" expect_fail "unlogged removal caught" build $SCRATCH
fresh; hk date_source "DESK-SET: scoring date set by the register" log
build $SCRATCH >/tmp/pl.out 2>&1 && grep -q "housekeeping edits as logged" /tmp/pl.out && grep -q "^# housekeeping_log: data/housekeeping-log.csv" manifest/entry-hashes-v2-$SCRATCH.csv && ok "logged removal accepted, printed and named in the manifest" || { bad "logged removal"; cat /tmp/pl.out; }
fresh; hk owner "Someone else" log
PATTERN="not a housekeeping removal in owner" expect_fail "logged owner edit refused" build $SCRATCH
fresh; hk date_source "DESK-SET: scoring date set by the register, now with added words" log
PATTERN="not a housekeeping removal in date_source" expect_fail "logged addition refused" build $SCRATCH
echo "14b. housekeeping in the test field (R-2026-10-25-A): logged deletion passes; logged OPEN refused; unlogged deletion fails"
TEST0=$(python3 -c "import csv;print(next(r['test'] for r in csv.DictReader(open('data/entries.csv',encoding='utf-8')) if r['id']=='EA-REFORM'))")
fresh; hk test "${TEST0:0:$(( ${#TEST0} - 10 ))}" log
build $SCRATCH >/tmp/pl.out 2>&1 && grep -q "housekeeping edits as logged" /tmp/pl.out && ok "logged test deletion accepted" || { bad "logged test deletion"; cat /tmp/pl.out; }
fresh; hk test "OPEN" log
PATTERN="not a housekeeping removal in test" expect_fail "logged test replaced with OPEN refused" build $SCRATCH
fresh; hk test "${TEST0:0:$(( ${#TEST0} - 10 ))}" nolog
PATTERN="CHANGED EA-REFORM\|HOUSEKEEPING EA-REFORM: log lists it but not fingerprint" expect_fail "unlogged test deletion caught" build $SCRATCH

echo "14c. neutral rewording (R-2026-12-03-A): the logged rewording builds; unlogged, wrong owner, added digit, changed URL and the test field are refused"
hk2(){ python3 - "$@" <<'PY'
import csv,sys,glob
sys.path.insert(0,'scripts'); import hash_entries as he
mode=sys.argv[1]
csv.field_size_limit(10**9)
log=list(csv.reader(open('data/housekeeping-log.csv',encoding='utf-8',newline='')))
mine=[r for r in log[1:] if r[4]=='reworded']
p='data/entries.csv'; rd=csv.DictReader(open(p,encoding='utf-8',newline='')); h=rd.fieldnames; rows=list(rd)
byid={r['id']:r for r in rows}
def pick(field,pred):
    for x in mine:
        if x[3]==field and pred(byid[x[2]][field]): return x[2]
    raise SystemExit('no fixture row for '+field)
if mode=='unlogged':
    rid='CPL-FREEZE'; field='owner'; new=byid[rid][field]
    log=[log[0]]+[r for r in log[1:] if r[2]!=rid]
elif mode=='owner':
    rid='CPL-FREEZE'; field='owner'; new='Someone else'
elif mode=='digit':
    field='measure'; rid=pick(field,lambda v:v!='OPEN'); new=byid[rid][field]+' 7'
elif mode=='url':
    field='date_source'; rid=pick(field,lambda v:'https://' in v); new=byid[rid][field].replace('https://','https://x.')
elif mode=='test':
    field='test'; rid='CPL-FREEZE'; new=byid[rid][field].replace('PASS','PASS (reworded)',1)
if mode!='unlogged':
    byid[rid][field]=new
    # the build compares with every earlier manifest, so the changed row needs one log line per earlier fingerprint
    seen=set()
    for mf in sorted(glob.glob('manifest/entry-hashes*.csv')):
        lay=None; fp=None
        for ln in open(mf,encoding='utf-8'):
            if ln.startswith('# canonical_version:'): lay=ln.split(':',1)[1].strip()
        for r in csv.DictReader(l for l in open(mf,encoding='utf-8') if not l.startswith('#')):
            if r['id']==rid: fp=r['entry_sha256']
        if fp and lay: seen.add((lay,fp))
    for lay,fp in sorted(seen):
        nf=he.fingerprint(byid[rid],lay)
        if fp!=nf: log.append(['2099-12-31','2099-12-31',rid,field,'reworded',lay,fp,nf])
csv.writer(open('data/housekeeping-log.csv','w',encoding='utf-8',newline=''),lineterminator='\n').writerows(log)
w=csv.DictWriter(open(p,'w',encoding='utf-8',newline=''),fieldnames=h,lineterminator='\r\n'); w.writeheader(); w.writerows(rows)
PY
}
fresh; build $SCRATCH >/tmp/pl.out 2>&1 && grep -q "housekeeping edits as logged" /tmp/pl.out && ok "logged rewording accepted (several cuts in one cell, owner credit)" || { bad "logged rewording"; cat /tmp/pl.out; }
fresh; hk2 unlogged
PATTERN="CHANGED CPL-FREEZE" expect_fail "unlogged rewording caught" build $SCRATCH
fresh; hk2 owner
PATTERN="not a housekeeping removal in owner" expect_fail "other owner refused" build $SCRATCH
fresh; hk2 digit
PATTERN="not a housekeeping removal in measure" expect_fail "added number refused" build $SCRATCH
fresh; hk2 url
PATTERN="not a housekeeping removal in date_source" expect_fail "changed URL refused" build $SCRATCH
fresh; hk2 test
PATTERN="not a housekeeping removal in test" expect_fail "reworded test refused" build $SCRATCH

unset REGISTER_OVERDUE
echo "15. one count: block, glance and section table reconcile; every section including DESK counted; ungrouped row fails"
fresh; python3 - <<'PY2' && ok "counts reconcile from data/entries.csv" || bad "counts"
import sys, re, csv; sys.path.insert(0, 'scripts'); import regcore as rc, backlog_counter as bc
_, rows = rc.read_source(rc.SOURCE); iso = open('README.md').read().split('counted as at ')[1].split(',')[0]
import datetime; iso = datetime.datetime.strptime(iso, '%d %B %Y').date().isoformat()
blk, c = bc.block(rows, iso)
assert c['total'] == len(rows) == c['promises'] + c['scoring_entries']
assert "| This desk's own commitments | %d |" % sum(1 for r in rows if r['section'] == 'DESK') in blk
tot = re.search(r"\| Total \| (\d+) \|", blk).group(1); assert int(tot) == len(rows)
assert blk in open('README.md').read()
ix = open('index.html').read(); m = re.search(r"(\d+) entries = (\d+) promises \+ (\d+) scoring entries", ix)
assert m and tuple(map(int, m.groups())) == (c['total'], c['promises'], c['scoring_entries'])
PY2
fresh; sed -i '/^MRNA-OS,/d' data/display-groups.csv
PATTERN="rows not grouped" expect_fail "ungrouped row caught" build $SCRATCH

echo "16. build stamp: a changed data file or a hand-edited count fails verify"
fresh; printf '\n' >> data/entries.csv
PATTERN="build stamp SHA-256" expect_fail "changed data file caught" python3 scripts/build_register.py --verify
fresh; sed -i 's/- \*\*Open:\*\* \([0-9]*\)\./- **Open:** 999./' README.md
PATTERN="README count block is not the block computed" expect_fail "hand-edited count caught" python3 scripts/build_register.py --verify

echo "17. overdue guard: a promise past its date with no dated scoring-pending reason stops the build"
fresh; unscored_promise; python3 scripts/add_entry.py redate --supersedes PIPE-TEST-UNSCORED-PROMISE --id PIPE-TEST-OD --scoring-date "1 Oct 2026" --date-source "DESK-SET: test overdue" >/dev/null 2>&1; fixture_record PIPE-TEST-OD
printf 'PIPE-TEST-OD,also_watched,"fixture: overdue redate of PIPE-TEST-UNSCORED-PROMISE"\n' >> data/display-groups.csv
PATTERN="OVERDUE PIPE-TEST-OD" expect_fail "overdue without reason caught" build $SCRATCH
printf 'PIPE-TEST-OD,2026-10-02,"test reason",2099-12-31\n' >> data/scoring-pending.csv
build $SCRATCH >/tmp/pl.out 2>&1 && grep -q "PIPE-TEST-OD" README.md && ok "dated reason accepted and shown" || { bad "pending reason"; cat /tmp/pl.out; }
fresh; PATTERN="OVERDUE CHECK FAILED" expect_fail "check_overdue fails when a reason lapses" python3 scripts/check_overdue.py 2099-12-31

echo "18. see_also notes render under Related rows with row links; overlaps section unchanged"
fresh; build $SCRATCH >/tmp/pl.out 2>&1 || { bad "build"; cat /tmp/pl.out; }
grep -q '<section class="related">' index.html && grep -q '<h2>Related rows</h2>' index.html && ok "Related rows section present" || bad "Related rows section missing"
grep -q 'href="#row-EA-REFORM">EA-REFORM</a>' index.html && grep -q 'href="#row-CHARTER-LIMIT-REG">CHARTER-LIMIT-REG</a>' index.html && ok "row ids linked to row anchors" || bad "row links"
grep -o '<section class="overlaps">.*</section><!-- /OVERLAPS -->' index.html | grep -q 'SA-EA-CHARTER\|Related rows\|CHARTER-LIMIT-REG' && bad "see_also leaked into overlaps" || ok "overlaps section has no see_also note"
grep -q '^## Related rows' README.md && ok "README shows Related rows" || bad "README Related rows"

echo "19. closed overlap pairs render under Overlaps reviewed (closed); open heading omitted when none remain (Barry t3335u)"
fresh; build $SCRATCH >/tmp/pl.out 2>&1 || { bad "build"; cat /tmp/pl.out; }
grep -q '<h2>Overlaps reviewed (closed)</h2>' index.html && ok "closed heading in index" || bad "closed heading missing in index"
grep -q '<h2>Possible overlaps under review</h2>' index.html && bad "open heading still in index" || ok "open heading omitted in index"
grep -q 'Review of OV-LEVELS (22 Oct 2026) closed 4 Nov 2026' index.html && grep -q 'Both record the tabling of the 2027 to 2029 Immigration Levels Plan' index.html && ok "both LEVELS notes kept verbatim in index" || bad "LEVELS notes missing in index"
grep -q 'Review of OV-FA3 (22 Oct 2026) closed 4 Nov 2026' index.html && grep -q 'Both test a Schedule 1 listing or a dated refusal for MVH' index.html && ok "both FA3 notes kept verbatim in index" || bad "FA3 notes missing in index"
grep -q '<h2>Overlaps reviewed (closed)</h2>' plain-english.html && ok "closed heading in plain-english" || bad "closed heading missing in plain-english"
grep -q '<h2>Possible overlaps under review</h2>' plain-english.html && bad "open heading still in plain-english" || ok "open heading omitted in plain-english"

echo "20. DELIVERED LATE (R3.11, Barry t3408u, t3409u, go 13 Nov 2026): a late row follows the original promise; FAILED, Recorded and promise counts do not move; no overdue trip; known-bad late rows refused"
late_fixture(){ python3 - "$@" <<'PY3'
import sys; sys.path.insert(0, 'scripts'); import regcore as rc, hash_entries as he
mode = sys.argv[1]; h, rows = rc.read_source(rc.SOURCE); byid = {r['id']: r for r in rows}
o = byid['AI4' if mode != 'nofail' else 'PIPE-TEST-UNSCORED-PROMISE']; new = dict(o)
new.update({'id': 'AI4-LATE-20270509', 'status': 'SCORED 9 May 2027: DELIVERED LATE (181 days late)', 'measure': 'https://example.org/late (read 14:05 CST 9 May 2027)',
            'cost_to_date': 'FAILED: fixture; no public figure', 'sort_date': '2027-05-09', 'supersedes_id': '', 'supersedes_hash': '', rc.FOLLOWS_COL: o['id']})
if mode == 'nofollows': new[rc.FOLLOWS_COL] = ''
if mode == 'supersedes': new['supersedes_id'] = 'AI4'; new['supersedes_hash'] = he.fingerprint(o)
errs = rc.validate(h, rows + [new])
if errs: print('\n'.join(errs)); sys.exit(1)
before = rc.count_states(rows, '2027-05-10'); after = rc.count_states(rows + [new], '2027-05-10')
st = lambda c, s: sum(1 for v in c['state'].values() if v == s)
assert after['promises'] == before['promises'] and after['scoring_entries'] == before['scoring_entries'] + 1, 'promise count moved'
assert all(st(after, s) == st(before, s) for s in ('PASS', 'FAILED', 'Recorded', 'Due', 'Open')), 'a state count moved'
assert after['state']['AI4'] == 'FAILED' and 'AI4-LATE-20270509' not in after['due_days'], 'original not FAILED or late row due'
open(rc.SOURCE, 'a', encoding='utf-8', newline='').write(rc.write_csv_text(h, [new]).split('\r\n', 1)[1])
print('late row appended')
PY3
}
fresh; late_fixture good >/tmp/pl.out 2>&1 && ok "late row validates; FAILED, Recorded, Open, Due and promise counts unchanged; AI4 still FAILED" || { bad "late row counts"; cat /tmp/pl.out; }
fixture_record AI4-LATE-20270509; printf 'AI4-LATE-20270509,also_watched,"fixture: DELIVERED LATE follows AI4"\n' >> data/display-groups.csv
REGISTER_OVERDUE=strict build $SCRATCH >/tmp/pl.out 2>&1 && ! grep -q "OVERDUE AI4-LATE\|SCORING DATE PASSED, NOT SCORED.*AI4-LATE" /tmp/pl.out && ok "build passes with the late row; no overdue or not-scored trip" || { bad "build with late row"; cat /tmp/pl.out; }
grep -Eq "AI4-LATE-20270509" README.md && grep -Eq "^([A-Za-z ]+ \| )?AI4 \| .* \| CLOSED: scored in AI4-SCORED-20261109 \| " README.md && ok "README keeps AI4 closed by its FAILED score and shows the late row" || bad "README late display"
fresh; PATTERN="needs follows_id" expect_fail "late row without follows_id refused" late_fixture nofollows
fresh; PATTERN="never uses supersedes_id" expect_fail "late row with supersedes_id refused" late_fixture supersedes
fresh; unscored_promise >/dev/null; PATTERN="has no FAILED score" expect_fail "late row on a promise with no FAILED score refused" late_fixture nofail
fresh; PATTERN="a scoring entry must cite the scored entry" expect_fail "ordinary SCORED row without supersedes_id still refused" python3 - <<'PY4'
import sys; sys.path.insert(0, 'scripts'); import regcore as rc
h, rows = rc.read_source(rc.SOURCE); new = dict({r['id']: r for r in rows}['AI4'])
new.update({'id': 'AI4-X', 'status': 'SCORED 9 May 2027: PASS', 'cost_to_date': 'FAILED: fixture', 'sort_date': '2027-05-09', 'supersedes_id': '', 'supersedes_hash': ''})
errs = rc.validate(h, rows + [new]); print('\n'.join(errs)); sys.exit(1 if errs else 0)
PY4

# 24 Dec 2026 (Barry go t5848u, GO-1248): prevention for the three bugs the red audit found in update 2026-12-24m.
# Each check reads the scratch copy only; the real files are never touched. "Today" is the box-local America/Resolute date.
CHECK_TODAY=$(TZ=America/Resolute date +%F)
check_assets(){ python3 - <<'PYA'
import os, sys
from html.parser import HTMLParser
from urllib.parse import urlsplit
# Public register pages: the root, start/ and simple-view/. archive/ holds saved copies of outside source pages,
# scripts/ holds prevention fixtures, and local/ and .guard/ are desk-only, so none of those are public pages.
SKIP_DIRS = {"local", ".git", ".guard", "archive", "scripts", "sources", "data", "manifest", "methods", "tests", "assets", "CORRECTIONS"}
EXTERNAL = ("http://", "https://", "mailto:", "#", "data:", "//", "javascript:", "tel:")
class Refs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.refs = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("src"): self.refs.append(("script src", a["src"]))
        if tag == "link" and a.get("href"): self.refs.append(("link href", a["href"]))
pages = []
for dp, dn, fn in os.walk("."):
    dn[:] = [d for d in dn if not (dp == "." and (d in SKIP_DIRS or d.startswith(".")))]
    pages += [os.path.join(dp, f) for f in fn if f.endswith(".html")]
pages.sort()
problems, checked = [], 0
for p in pages:
    r = Refs(); r.feed(open(p, encoding="utf-8", errors="replace").read())
    for kind, ref in r.refs:
        ref = ref.strip()
        if not ref or ref.lower().startswith(EXTERNAL): continue
        path = urlsplit(ref).path
        if not path: continue
        target = os.path.normpath(os.path.join(".", path.lstrip("/")) if path.startswith("/") else os.path.join(os.path.dirname(p), path))
        checked += 1
        if not os.path.isfile(target):
            problems.append("MISSING LOCAL ASSET %s: %s=\"%s\" (no file %s)" % (os.path.normpath(p), kind, ref, target))
if not pages: problems.append("MISSING LOCAL ASSET: no public HTML pages found")
if problems:
    print("\n".join(problems)); sys.exit(1)
print("local assets: %d pages, %d local script/link references, all present" % (len(pages), checked))
PYA
}
check_feed(){ python3 - "$CHECK_TODAY" <<'PYF'
import sys, datetime as dt
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
today = dt.date.fromisoformat(sys.argv[1])
CST = dt.timezone(dt.timedelta(hours=-6))
problems = []
try:
    root = ET.parse("feed.xml").getroot()
except Exception as e:
    print("FEED INVALID: feed.xml does not parse as XML: %s" % e); sys.exit(1)
if root.tag != "rss" or root.get("version") != "2.0":
    problems.append("FEED INVALID: root is <%s version=%s>, expected <rss version=\"2.0\">" % (root.tag, root.get("version")))
if root.find("channel") is None:
    problems.append("FEED INVALID: no <channel>")
items = root.findall("./channel/item")
if not items:
    problems.append("FEED INVALID: no <item> in feed.xml")
latest = None
for n, it in enumerate(items, 1):
    title = (it.findtext("title") or "").strip()[:60]
    raw = it.findtext("pubDate")
    if raw is None or not raw.strip():
        problems.append("FEED INVALID: item %d (%s) has no pubDate" % (n, title)); continue
    try:
        d = parsedate_to_datetime(raw.strip())
    except Exception:
        problems.append("FEED INVALID: item %d (%s) pubDate %r is not an RFC 822 date" % (n, title, raw)); continue
    day = (d.astimezone(CST) if d.tzinfo else d).date()
    latest = day if latest is None or day > latest else latest
    if day > today:
        problems.append("FEED FUTURE DATE: item %d (%s) pubDate %s is after today %s" % (n, title, day.isoformat(), today.isoformat()))
if problems:
    print("\n".join(problems)); sys.exit(1)
print("feed.xml: RSS 2.0, %d items, latest pubDate %s, none after today %s" % (len(items), latest.isoformat(), today.isoformat()))
PYF
}
check_ics(){ python3 - "$CHECK_TODAY" <<'PYI'
import sys, re, csv, io
sys.path.insert(0, "scripts")
import regcore as rc
today = sys.argv[1]
problems = []
try:
    text = open("scoring-dates.ics", encoding="utf-8", newline="").read()
except OSError as e:
    print("ICS INVALID: %s" % e); sys.exit(1)
lines = [l for l in re.sub(r"\r?\n[ \t]", "", text.replace("\r\n", "\n")).split("\n") if l != ""]
if not lines or lines[0] != "BEGIN:VCALENDAR" or lines[-1] != "END:VCALENDAR":
    problems.append("ICS INVALID: scoring-dates.ics must start with BEGIN:VCALENDAR and end with END:VCALENDAR")
events, cur = [], None
for l in lines:
    if l == "BEGIN:VEVENT": cur = []
    elif l == "END:VEVENT":
        if cur is None: problems.append("ICS INVALID: END:VEVENT without BEGIN:VEVENT")
        else: events.append(cur)
        cur = None
    elif cur is not None: cur.append(l)
if cur is not None: problems.append("ICS INVALID: VEVENT not closed")
uids = []
for n, ev in enumerate(events, 1):
    u = [l[4:] for l in ev if l.startswith("UID:")]
    if len(u) != 1: problems.append("ICS INVALID: VEVENT %d has %d UID lines" % (n, len(u))); continue
    uids.append(u[0].split("@", 1)[0])
dups = sorted({u for u in uids if uids.count(u) > 1})
if dups: problems.append("ICS DUPLICATE UID: %s" % ", ".join(dups))
# Expected set: the same classification build_feeds.py uses (regcore.count_states; Open or Due, valid sort_date,
# and Due or sort_date on or after today). Computed here from data/entries.csv, not by calling the generator.
rows = list(csv.DictReader(io.StringIO(open("data/entries.csv", encoding="utf-8-sig").read())))
state = rc.count_states(rows, today)["state"]
byid = {r["id"]: r for r in rows}
safe = lambda rid: re.sub(r"[^A-Za-z0-9._-]", "_", rid)
expected, due = set(), set()
for rid, st in state.items():
    if st not in ("Open", "Due"): continue
    sd = (byid[rid].get("sort_date") or "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", sd): continue
    if st == "Due" or sd >= today:
        expected.add(safe(rid))
        if st == "Due": due.add(safe(rid))
have = set(uids)
if len(events) != len(expected):
    problems.append("ICS COUNT: %d VEVENTs, expected %d Open and Due rows with a scoring date on %s" % (len(events), len(expected), today))
missing_due = sorted(due - have)
if missing_due: problems.append("ICS MISSING DUE: %s" % ", ".join(missing_due))
missing = sorted(expected - have - due)
if missing: problems.append("ICS MISSING OPEN: %s" % ", ".join(missing))
extra = sorted(have - expected)
if extra: problems.append("ICS UNEXPECTED EVENT: %s" % ", ".join(extra))
if problems:
    print("\n".join(problems)); sys.exit(1)
print("scoring-dates.ics: %d VEVENTs, unique UIDs, matches %d Open and Due rows including %d Due (%s) on %s" % (len(events), len(expected), len(due), ", ".join(sorted(due)), today))
PYI
}

echo "21. local HTML assets: every script src and link href on the public pages points to a file that exists (red audit 24 Dec 2026, Barry go t5848u)"
fresh; check_assets >/tmp/pl.out 2>&1 && ok "$(cat /tmp/pl.out)" || { bad "missing local asset on a public page"; cat /tmp/pl.out; }
fresh; sed -i 's#</head>#<script src="assets/theme.js"><\/script>\n</head>#' intake.html
PATTERN="MISSING LOCAL ASSET intake.html" expect_fail "script src assets/theme.js on intake.html caught" check_assets
fresh; sed -i 's#href="../assets/chr.css"#href="../assets/chr-missing.css"#' simple-view/index.html
PATTERN="MISSING LOCAL ASSET simple-view/index.html" expect_fail "missing stylesheet in simple-view caught" check_assets

echo "22. feed.xml: valid RSS 2.0 with at least one item, and no item pubDate later than today ($CHECK_TODAY) (red audit 24 Dec 2026, Barry go t5848u)"
fresh; check_feed >/tmp/pl.out 2>&1 && ok "$(cat /tmp/pl.out)" || { bad "feed.xml check"; cat /tmp/pl.out; }
fresh; python3 - <<'PY'
import datetime as dt
from email.utils import format_datetime
p = "feed.xml"; s = open(p, encoding="utf-8").read()
future = format_datetime(dt.datetime(2027, 6, 30, 12, 0, 0, tzinfo=dt.timezone(dt.timedelta(hours=-6))))
i = s.index("<pubDate>") + len("<pubDate>"); j = s.index("</pubDate>", i)
open(p, "w", encoding="utf-8").write(s[:i] + future + s[j:])
PY
PATTERN="FEED FUTURE DATE" expect_fail "future pubDate in feed.xml caught" check_feed

echo "23. scoring-dates.ics: valid calendar, unique UIDs, and one VEVENT for every Open and Due row with a scoring date, including every Due row (red audit 24 Dec 2026, Barry go t5848u)"
fresh; check_ics >/tmp/pl.out 2>&1 && ok "$(cat /tmp/pl.out)" || { bad "scoring-dates.ics check"; cat /tmp/pl.out; }
# Negative fixture: drop one live VEVENT (any Due row first, else the first Open row) and expect the check to catch it.
# Picked at run time so the test never goes quiet when a named row is scored (fix 31 Dec 2026, replaces the fixed DSL2 and DSRB-SIGN-2026 fixtures).
fresh; DROP_UID=$(python3 - "$CHECK_TODAY" <<'PY'
import sys, re, csv, io
sys.path.insert(0, "scripts")
import regcore as rc
today = sys.argv[1]
s = open("scoring-dates.ics", encoding="utf-8", newline="").read()
uids = re.findall(r"BEGIN:VEVENT\r\nUID:([^@\r\n]+)@", s)
rows = list(csv.DictReader(io.StringIO(open("data/entries.csv", encoding="utf-8-sig").read())))
state = rc.count_states(rows, today)["state"]
safe = lambda rid: re.sub(r"[^A-Za-z0-9._-]", "_", rid)
due = [u for u in uids if any(safe(r) == u and st == "Due" for r, st in state.items())]
pick = (due or uids or [""])[0]
assert pick, "fixture: no VEVENT found in scoring-dates.ics"
s2 = re.sub(r"BEGIN:VEVENT\r\nUID:" + re.escape(pick) + r"@.*?END:VEVENT\r\n", "", s, count=1, flags=re.S)
assert s2 != s, "fixture: event %s not removed" % pick
open("scoring-dates.ics", "w", encoding="utf-8", newline="").write(s2)
print(pick)
PY
)
PATTERN="ICS MISSING" expect_fail "dropped live row ${DROP_UID} in scoring-dates.ics caught" check_ics

echo; [ $fails -eq 0 ] && echo "PIPELINE TESTS: ALL PASSED" || echo "PIPELINE TESTS: $fails FAILED"; exit $fails
