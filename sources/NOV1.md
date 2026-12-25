# SOURCES RECORD: NOV1

Status: PARTLY SOURCED
Claim coverage: partial
Claim tested (row wording, verbatim): Outside file. 500,000 tonnes of Russian diesel reported delivered in November, or a dated non delivery. Recorded, not scored PASS or FAILED: either is recorded as fact.
Claim class: OUTSIDE-CLAIM (reclassified 2026-10-27, batch 3)
Test definition: desk publication https://github.com/citizenheldrecord/register/blob/main/public-live-rows-2026-10-17.csv, line "DESK-SET: end of the reported November delivery month (row)". It defines the pass test and the scoring date only; it is a lead, not a source.
Superseded and recorded by: NOV1-SCORED-20261203 (recorded 3 December 2026: November 2026, not delivered). The original row NOV1 stays unedited in data/entries.csv; the verified sources below are linked from sources/NOV1-SCORED-20261203.md.

## Source 1
- Row ID: NOV1
- Claim tested: Reuters 27 November 2026 reported that no Russian diesel cargoes have discharged in the US since the October deal
- Primary URL: https://www.reuters.com/business/energy/russia-is-contact-with-us-diesel-supply-novak-says-2026-11-27/
- Publisher: Reuters
- Source type: market reporter dispatch (row owner includes market reporters)
- Document date: 2026-11-27
- Exact supporting line (verbatim, straight quotes): "though to date no Russian diesel cargoes have discharged in the US since the deal."
- Supports: partial (press-class wire text; the report is dated 27 November, three days before the month ended; no OFAC, Treasury, EIA or customs trade record opened)
- Read date: 2026-12-03 04:29 CST
- Read by: register scorer
- Notes: Linked from scored companion record sources/NOV1-SCORED-20261203.md on 25 December 2026 (Phase 1 backfill, Barry go t5884u).

## Source 2
- Row ID: NOV1
- Claim tested: no report that a Russian diesel cargo discharged in the US during November; the last tanker bound for the US turned away on 1 December 2026
- Primary URL: https://gcaptain.com/russian-diesel-tanker-turns-away-from-u-s-after-three-week-standoff/
- Publisher: gCaptain, carrying a Reuters report of 1 December 2026
- Source type: market reporter dispatch (Reuters text)
- Document date: 2026-12-01
- Exact supporting line (verbatim, straight quotes): "Other tankers carrying Russian diesel which had signaled the Atlantic coast as their destination later altered course, shipping data showed."
- Supports: partial (after the month; consistent with Source 1, not a month-end trade record)
- Read date: 2026-12-03 04:33 CST
- Read by: register scorer

## Leads (not sources)
- https://github.com/citizenheldrecord/register/blob/main/public-live-rows-2026-10-17.csv (desk publication; test definition "DESK-SET: end of the reported November delivery month (row)")

## History
- 2026-10-27 (batch 4): none found; no holder primary read against this row as of 2026-10-27 (reason class: no primary exists yet).
- 2026-12-03: recorded as November 2026, not delivered by companion row NOV1-SCORED-20261203 (partial, Reuters wire text only).
