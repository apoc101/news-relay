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
