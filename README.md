# news-relay

Public relay for the Stock-Crawler. Some press-release wires refuse Cloudflare's servers, so
GitHub Actions fetches their public RSS feeds here and force-pushes them to the `data` branch:

- `data/globenewswire.xml`: GlobeNewswire, public companies (every 5 minutes on weekdays, hourly at weekends)

The crawler reads `https://raw.githubusercontent.com/apoc101/news-relay/data/globenewswire.xml`.
Nothing private lives here. Actions minutes are free on public repositories.
