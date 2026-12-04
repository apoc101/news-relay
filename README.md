# news-relay

Public relay for the Stock-Crawler. Some sources refuse Cloudflare's servers some of the time,
so GitHub Actions keeps copies of their public feeds on the `data` branch every 5 minutes:

- `stocktitan.xml`: StockTitan's latest 100 press releases
- `tradehalts.xml`: Nasdaq's trade halt feed

The crawler falls back to these copies when its own request is refused. Nothing private lives
here. Actions minutes are free on public repositories.
