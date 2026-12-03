# SOURCES RECORD: MLO-ANNMEAN-20310131

Status: PROMISE SOURCED, OUTCOME PENDING
Claim coverage: promise full, outcome pending
Claim tested (row wording, verbatim): PASS: NOAA's Global Monitoring Laboratory Mauna Loa annual mean file (https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_mlo.txt), read on or after 31 Jan 2031, shows the 2029 annual mean below the 2028 annual mean and the 2030 annual mean below the 2029 annual mean. FAILED: otherwise
Test definition: desk test proposed in itchy/PROPOSED-fixes-mauna-loa-corridor-2026-12-03.md decision (b); Barry go card t4698s23552, 3 Dec 2026 ("enter the new WATCH row"). Date basis: the essay's own horizon, "continued year-on-year increases through 2030"; 31 Jan 2031 is the Register's date, not a holder date. The file's latest rows today are 2024 424.61 and 2025 427.35 ppm, so the 2029 and 2030 values do not exist yet.

## Source 1
- Row ID: MLO-ANNMEAN-20310131
- Claim tested: the scoring primary is NOAA GML's Mauna Loa annual mean file, which will be read on or after 31 Jan 2031 for the 2028, 2029 and 2030 annual means.
- Primary URL: https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_mlo.txt
- Publisher: NOAA Global Monitoring Laboratory
- Source type: official government data file (NOAA Global Monitoring Laboratory, Mauna Loa annual mean CO2)
- Document date: file read 2026-12-03 15:33 CST; latest annual mean in the file is 2025
- Exact supporting line (verbatim, straight quotes): "2025   427.35     0.12"
- Supports: full (identifies the series and the year-by-year values the test compares; the 2029 and 2030 means are pending)
- Read date: 2026-12-03 15:33 CST (live fetch, HTTP 200, 3696 bytes)
- Read by: desk; saved page text at /workspace/sovereign-realism/itchy/mauna-loa-check-2026-12-03/co2_annmean_mlo.txt (sha256 13f0d4d8afc6919279b2ffa2e14df8feadfac5adf19c71ef0c4f0a2f3df75018)
- Wayback snapshot URL: http://web.archive.org/web/20261202133655/https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_mlo.txt
- Notes: Wayback availability API read 2026-12-03 CST, closest capture 20261202133655, status 200. Not opened through tools/check_archive_link.py in this run; the saved live copy above is the capture of record. NOAA's publication month for each year's annual mean was not checked; recheck by 15 Jan 2031.

## Leads (not sources)
- https://gml.noaa.gov/ccgg/trends/weekly.html (weekly page; "The value of 280 ppm is chosen as representative of pre-industrial air ..."; read 2026-12-03 CST; context only)

## Desk action
Score on 31 Jan 2031: read the NOAA annual mean file, compare 2029 with 2028 and 2030 with 2029, record PASS only if both are declines, otherwise FAILED (blocking layer and priced cost per the failure protocol). Desk owner Barry E. Sharp. Job booking is a dispatcher change and waits for Barry's say.
