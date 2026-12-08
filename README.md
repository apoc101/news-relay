# news-relay

Public relay for the Stock-Crawler. Some sources refuse Cloudflare's servers some of the time,
so GitHub Actions keeps copies of their public feeds on the `data` branch, every 2 minutes in US
trading hours and every 15 minutes otherwise. GitHub skips most scheduled starts, so each run
keeps going for about 50 minutes and then starts the next one; the schedule only restarts it:

- `stocktitan.xml`: StockTitan's latest 100 press releases
- `tradehalts.xml`: Nasdaq's trade halt feed
- `borrow.txt`, `borrow-changes.txt`: IBKR's shortable-stocks file (fees, shares available)

The crawler falls back to these copies when its own request is refused. Nothing private lives
here. Actions minutes are free on public repositories.

## SEC form history (`sec-history` branch)

`scripts/sec_history.py` (workflow "SEC form history", weekly) reads EDGAR's quarterly master
index from 2015 and keeps registrations, prospectuses (424B*), 13D/13G, tender offers,
delistings (25, 25-NSE), deregistrations (15-*), de-SPAC closings (8-K12*), EFFECT and RW:

- `forms-YYYY.csv.gz`: `filed_date, form, cik, ticker, tickers_all, company, accession, n_entities, subject_guess`
- `tickers.csv.gz`: SEC's current CIK to ticker map
- `manifest.json`: quarters read, row counts, column notes

Read them at `https://raw.githubusercontent.com/apoc101/news-relay/sec-history/<file>`.
Tickers come from SEC's current map, so delisted companies have none: join on `cik` where you can.
