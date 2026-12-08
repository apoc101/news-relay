#!/usr/bin/env python3
"""SEC filing-form history for the Stock-Crawler's research users (bot research loop).

Reads EDGAR's quarterly master index (one file per quarter, every filing with CIK, company,
form type and date) and keeps the forms that carry dilution, ownership, tender and listing
events. No document text is fetched: one request per quarter, about 45 for 2015 to now.

Writes into OUT (a checkout of the `sec-history` branch):
  forms-YYYY.csv.gz   one row per (filing, entity): filed_date, form, cik, ticker, tickers_all,
                      company, accession, n_entities, subject_guess
  tickers.csv.gz      SEC's current CIK -> ticker map (company_tickers.json)
  manifest.json       quarters read, row counts, forms kept, when

Usage: sec_history.py OUT [FIRST_YEAR]   (years before FIRST_YEAR keep their existing files)
Standard library only. SEC asks for a User-Agent naming the requester (SEC_USER_AGENT).
"""
import csv
import datetime as dt
import gzip
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

UA = os.environ.get("SEC_USER_AGENT") or "Stock-Crawler research relay (+https://github.com/apoc101/news-relay)"
START_YEAR = 2015

# Registrations and prospectuses (dilution), ownership (13D activists, 13G passive), tender
# offers, delisting and deregistration, de-SPAC closings, effectiveness and withdrawals.
EXACT = {
    "S-1", "S-1/A", "S-1MEF", "S-3", "S-3/A", "S-3ASR", "S-3MEF", "S-3D", "S-3DPOS",
    "F-1", "F-1/A", "F-1MEF", "F-3", "F-3/A", "F-3ASR", "F-3MEF", "F-3D", "F-3DPOS",
    "S-4", "S-4/A", "F-4", "F-4/A",
    "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A",
    "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A",
    "SC TO-T", "SC TO-T/A", "SC TO-I", "SC TO-I/A", "SC 14D9", "SC 14D9/A",
    "25", "25-NSE", "25-NSE/A", "15-12G", "15-12B", "15-15D", "15F-12G", "15F-12B",
    "8-K12B", "8-K12G3", "8-K12G2", "EFFECT", "RW",
}
PREFIXES = ("424B",)
# Forms filed by a holder about a subject company: the index lists both under the same accession.
TWO_PARTY = ("SC 13", "SCHEDULE 13", "SC TO-T", "SC 14D9")


def wanted(form: str) -> bool:
    return form in EXACT or form.startswith(PREFIXES)


def subject_guesses(form: str, ciks: set, accession: str, tickers: dict) -> dict:
    """CIK -> 1 when that entity is probably the subject company of the filing, else 0.

    Single-entity forms: always 1. Holder-about-subject forms (13D, 13G, third-party tender):
    an accession number starts with the submitter's CIK, so when one entity submitted the filing
    itself (as banks and big funds do for 13G), it is the holder and the other entity is the
    subject. Otherwise (a filing agent submitted it) the one entity with a listed ticker is the
    likely subject. A 14D-9 is filed by the subject company itself, so it skips the first rule.
    """
    if len(ciks) == 1 or not form.startswith(TWO_PARTY):
        return {c: 1 for c in ciks}
    try:
        submitter = int(accession.split("-", 1)[0])
    except ValueError:
        submitter = None
    others = [c for c in ciks if c != submitter]
    if submitter in ciks and not form.startswith("SC 14D9"):
        if len(others) == 1:
            return {c: int(c == others[0]) for c in ciks}
        # Several holders filed together: of the rest, the one listed entity is the subject.
        listed = [c for c in others if c in tickers]
        return {c: int(len(listed) == 1 and c == listed[0]) for c in ciks}
    listed = [c for c in ciks if c in tickers]
    return {c: int(len(listed) == 1 and c == listed[0]) for c in ciks}


def get(url: str, tries: int = 4) -> bytes:
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=120) as res:
                body = res.read()
                if res.headers.get("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
                    body = gzip.decompress(body)
                return body
        except urllib.error.HTTPError as err:
            if err.code == 404:
                raise
            if attempt == tries - 1:
                raise
            print(f"  {url}: HTTP {err.code}, retrying", flush=True)
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt == tries - 1:
                raise
            print(f"  {url}: {err}, retrying", flush=True)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def ticker_map() -> dict:
    data = json.loads(get("https://www.sec.gov/files/company_tickers.json"))
    out: dict = {}
    for row in data.values():
        out.setdefault(int(row["cik_str"]), []).append(row["ticker"])
    return out


def quarter_rows(year: int, q: int) -> list:
    base = f"https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{q}/"
    try:
        text = get(base + "master.gz").decode("latin-1")
    except urllib.error.HTTPError as err:
        if err.code != 404:
            raise
        text = get(base + "master.idx").decode("latin-1")
    rows = []
    body = text.split("\n-----", 1)[-1].split("\n", 1)[-1]
    for line in body.splitlines():
        parts = line.split("|")
        if len(parts) != 5:
            continue
        cik, company, form, filed, filename = parts
        form = form.strip()
        if not wanted(form):
            continue
        accession = filename.rsplit("/", 1)[-1].removesuffix(".txt")
        rows.append((filed.strip(), form, int(cik), company.strip(), accession))
    return rows


def write_gz_csv(path: str, header: list, rows: list) -> None:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    # mtime=0 keeps the bytes identical when the content is, so unchanged years make no diff.
    with open(path, "wb") as f:
        f.write(gzip.compress(buf.getvalue().encode("utf-8"), mtime=0))


def main() -> int:
    out = sys.argv[1]
    first_year = int(sys.argv[2]) if len(sys.argv) > 2 else START_YEAR
    os.makedirs(out, exist_ok=True)
    manifest_path = os.path.join(out, "manifest.json")
    manifest = {"quarters": {}}
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            manifest = json.load(f)
    tickers = ticker_map()
    print(f"ticker map: {len(tickers)} CIKs", flush=True)
    today = dt.date.today()
    current_q = (today.month - 1) // 3 + 1
    for year in range(max(first_year, START_YEAR), today.year + 1):
        year_rows = []
        for q in range(1, 5):
            if year == today.year and q > current_q:
                break
            rows = quarter_rows(year, q)
            # Entities per accession: a 13D or 13G lists the holder and the subject company.
            per_acc: dict = {}
            for r in rows:
                per_acc.setdefault(r[4], set()).add(r[2])
            guesses: dict = {}
            for filed, form, cik, company, acc in rows:
                ciks = per_acc[acc]
                tick = tickers.get(cik, [])
                n = len(ciks)
                if acc not in guesses:
                    guesses[acc] = subject_guesses(form, ciks, acc, tickers)
                guess = guesses[acc][cik]
                year_rows.append((filed, form, cik, tick[0] if tick else "", " ".join(tick), company, acc, n, guess))
            manifest["quarters"][f"{year}Q{q}"] = {"rows": len(rows), "read_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            print(f"{year} Q{q}: {len(rows)} rows", flush=True)
            time.sleep(0.5)
        year_rows.sort()
        write_gz_csv(os.path.join(out, f"forms-{year}.csv.gz"),
                     ["filed_date", "form", "cik", "ticker", "tickers_all", "company", "accession", "n_entities", "subject_guess"], year_rows)
    write_gz_csv(os.path.join(out, "tickers.csv.gz"), ["cik", "ticker", "tickers_all"],
                 sorted((c, t[0], " ".join(t)) for c, t in tickers.items()))
    manifest.update({
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "EDGAR full-index master files (https://www.sec.gov/Archives/edgar/full-index/)",
        "forms": sorted(EXACT) + [p + "*" for p in PREFIXES],
        "columns": {
            "filed_date": "date the filing was made (EDGAR's filing date, New York)",
            "form": "form type as filed (amendments end in /A)",
            "cik": "SEC company id of this entity",
            "ticker": "this CIK's ticker in SEC's CURRENT map; empty for delisted or renamed companies",
            "tickers_all": "every current ticker for the CIK, space-separated",
            "company": "entity name as of the filing",
            "accession": "filing id; https://www.sec.gov/Archives/edgar/data/<cik>/<accession>.txt",
            "n_entities": "entities listed under the same filing (13D/13G/tender: filer and subject)",
            "subject_guess": "1 when this row is probably the subject company (always 1 for single-entity forms); for 13D/13G/tender the entity that submitted the filing itself (accession prefix) counts as the holder",
        },
        "ticker_map_ciks": len(tickers),
    })
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
