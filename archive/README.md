# Source copies you can check yourself

From 30 November 2026 the Citizen Held Record keeps its own copy of each source page, so the record does not depend on any one outside archive.

## What is in each folder

Each copy sits in `archive/<date>/<page-name>-<time>/` and holds:

- `page.warc`: the full exchange with the source website, request and reply, in the standard web-archive format.
- `page.html`: the page exactly as the website sent it.
- `page.txt`: the plain text of that page.
- `screenshot.png` and `page.pdf`: what the page looked like.
- `capture.json`: the address, the read time and the tools used.
- `SHA256SUMS.txt`: a SHA-256 fingerprint of every file above. Change one character in any file and its fingerprint no longer matches.
- `SHA256SUMS.txt.<service>.tsr`: signed timestamps from independent timestamp services (RFC 3161), over the fingerprint list. They prove the list, and so every file in it, existed at the signed time. Nobody, including us, can backdate or swap a file later without breaking them.
- `tsa-certs/`: the timestamp services' certificates used for the check.
- `witnesses.json`: whether the Wayback Machine and archive.today also took a copy at the time. When they did not, the record says so; the copy here still stands on its own.

Every copy has one line in `data/source-archive.csv`, which only ever grows.

## How to check a copy

You need Python 3 and the `openssl` command line tool.

1. Download the folder and `verify_source_archive.py` from this directory.
2. Run `python3 verify_source_archive.py <folder>`.
3. Add `--manifest-sha256 <value>` with the `manifest_sha256` from that copy's line in `data/source-archive.csv` to check the record line too.

It re-hashes every file, checks each timestamp with `openssl ts -verify`, and prints the signed time and the fingerprint of each certificate it trusted. It ends with VERIFY OK only when every file matches and at least one timestamp checks out, and VERIFY FAILED naming the problem otherwise.

To be sure the certificates in `tsa-certs/` are the real ones, compare the printed fingerprints with the ones the services publish: FreeTSA at https://freetsa.org/files/cacert.pem, and for Sectigo the USERTrust RSA root that ships in standard certificate stores.

You can also check by hand: `sha256sum -c SHA256SUMS.txt`, then `openssl ts -verify -data SHA256SUMS.txt -in SHA256SUMS.txt.freetsa.tsr -CAfile tsa-certs/freetsa-cacert.pem -untrusted tsa-certs/freetsa-tsa.crt`.
