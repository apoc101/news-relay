"""IBKR's public shortable-stocks file, compacted for the crawler's Worker.

Writes, in the folder given as the first argument:
  borrow.txt          "<!-- fetched ISO -->", "# file <IBKR's own timestamp>", then one line per
                      US stock: SYMBOL|rebate_pct_year|fee_pct_year|available_shares, sorted.
                      available_shares ">10000000" is written as 10000000.
  borrow-changes.txt  "<!-- fetched ISO -->", then one line per change seen in the last 48 hours:
                      ISO|SYMBOL|kind|old_fee|new_fee|old_available|new_available
                      kind: unavailable (available fell to 0), delisted (gone from the file),
                      fee-over-50 (fee rose past 50% a year), fee-doubled (fee at least doubled
                      and now 10% or more), available (back from 0).
The previous copies are read from the folder before they are replaced (the workflow restores
them from the relay's data branch). Exits 1 if neither IBKR host answers, leaving them as they were.
"""
import ftplib
import io
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

out = Path(sys.argv[1])
now = datetime.now(timezone.utc).replace(microsecond=0)
stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch() -> str | None:
    # ftp2 answers GitHub's runners; ftp3 timed out from them when tested (2026-12-06).
    for host in ("ftp2.interactivebrokers.com", "ftp3.interactivebrokers.com"):
        try:
            ftp = ftplib.FTP(host, timeout=40)
            ftp.login("shortstock", "")
            buf = io.BytesIO()
            ftp.retrbinary("RETR usa.txt", buf.write)
            ftp.quit()
            return buf.getvalue().decode("latin-1")
        except Exception as e:  # noqa: BLE001
            print(f"::warning::IBKR {host}: {e!r}")
    return None


def number(s: str) -> float | None:
    s = s.strip().lstrip(">")
    try:
        return float(s)
    except ValueError:
        return None


def decimal(v: float | None) -> str:
    return "" if v is None else ("%.4f" % v).rstrip("0").rstrip(".")


def parse(text: str) -> tuple[str, dict[str, tuple[str, str, int]]]:
    file_time, rows = "", {}
    for line in text.splitlines():
        if line.startswith("#BOF"):
            file_time = " ".join(line.split("|")[1:3]).strip()
            continue
        if not line or line.startswith("#"):
            continue
        f = line.split("|")
        if len(f) < 8 or f[1].strip() != "USD":
            continue
        sym = f[0].strip().replace(" ", ".")
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", sym):  # bonds (CUSIPs) and odd entries
            continue
        rebate, fee, avail = number(f[5]), number(f[6]), number(f[7])
        rows[sym] = (decimal(rebate), decimal(fee), int(avail or 0))
    return file_time, rows


def previous(path: Path) -> dict[str, tuple[str, str, int]]:
    rows = {}
    if not path.exists():
        return rows
    for line in path.read_text().splitlines():
        if line.startswith(("<!--", "#")):
            continue
        f = line.split("|")
        if len(f) == 4:
            rows[f[0]] = (f[1], f[2], int(f[3] or 0))
    return rows


text = fetch()
if text is None:
    sys.exit(1)
file_time, rows = parse(text)
if len(rows) < 1000:
    print(f"::warning::IBKR file has only {len(rows)} US rows; keeping the previous copy")
    sys.exit(1)

old = previous(out / "borrow.txt")
fee = lambda r: float(r[1]) if r and r[1] else None  # noqa: E731
changes = []
if old:
    for sym, now_r in rows.items():
        was = old.get(sym)
        if was is None:
            continue
        kinds = []
        if was[2] > 0 and now_r[2] == 0:
            kinds.append("unavailable")
        if was[2] == 0 and now_r[2] > 0:
            kinds.append("available")
        f0, f1 = fee(was), fee(now_r)
        if f0 is not None and f1 is not None:
            if f0 <= 50 < f1:
                kinds.append("fee-over-50")
            elif f1 >= 10 and f1 >= 2 * f0 and f0 > 0:
                kinds.append("fee-doubled")
        for k in kinds:
            changes.append(f"{stamp}|{sym}|{k}|{was[1]}|{now_r[1]}|{was[2]}|{now_r[2]}")
    for sym, was in old.items():
        if sym not in rows:
            changes.append(f"{stamp}|{sym}|delisted|{was[1]}||{was[2]}|0")

cutoff = (now - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
kept = []
changes_path = out / "borrow-changes.txt"
if changes_path.exists():
    kept = [l for l in changes_path.read_text().splitlines() if l and not l.startswith("<!--") and l[:20] >= cutoff]
with changes_path.open("w") as f:
    f.write(f"<!-- fetched {stamp} -->\n" + "".join(l + "\n" for l in kept + changes))
with (out / "borrow.txt").open("w") as f:
    f.write(f"<!-- fetched {stamp} -->\n# file {file_time}\n")
    for sym in sorted(rows):
        r = rows[sym]
        f.write(f"{sym}|{r[0]}|{r[1]}|{r[2]}\n")
print(f"borrow.txt: {len(rows)} US stocks, IBKR file time {file_time}; {len(changes)} changes this run, {len(kept) + len(changes)} in 48h")
