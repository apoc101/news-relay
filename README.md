# news-relay

Public relay for the Stock-Crawler. Some sources refuse Cloudflare's servers some of the time,
so GitHub Actions keeps copies of their public feeds on the `data` branch, about hourly while US
markets trade and every four hours otherwise. Each run is one short fetch:

- `stocktitan.xml`: StockTitan's latest 100 press releases
- `tradehalts.xml`: Nasdaq's trade halt feed
- `borrow.txt`, `borrow-changes.txt`: IBKR's shortable-stocks file (fees, shares available)

The crawler falls back to these copies when its own request is refused. Nothing private lives
here.
