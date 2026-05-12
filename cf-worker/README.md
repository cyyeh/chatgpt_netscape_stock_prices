# Cloudflare Worker: Nasdaq CSV proxy

A tiny, allowlist-only proxy that fetches the Nasdaq Composite daily-close CSV from FRED or Stooq and returns it with permissive CORS headers, so the browser-side chart can load the data from any origin.

## Routes

| Path | Upstream |
| --- | --- |
| `GET /` | text health/listing |
| `GET /healthz` | text health/listing |
| `GET /fred` | `https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM` |
| `GET /stooq-ndq` | `https://stooq.com/q/d/l/?s=^ndq&i=d` |
| `GET /stooq-ixic` | `https://stooq.com/q/d/l/?s=^ixic&i=d` |

Responses are cached at the edge for 1 hour. Only those three URLs are reachable — it is not an open proxy.

## Deploy via Wrangler

Prerequisites: a Cloudflare account and `npm`.

```bash
npm install -g wrangler
cd cf-worker
wrangler login
wrangler deploy
```

Wrangler prints the deployed URL, e.g. `https://nasdaq-csv-proxy.<your-subdomain>.workers.dev`.

## Deploy via the Cloudflare dashboard

If you don't want to install `wrangler`:

1. Cloudflare dashboard → **Workers & Pages** → **Create** → **Hello World**.
2. Name it `nasdaq-csv-proxy`.
3. Paste the contents of `src/worker.js` into the editor and **Save and deploy**.
4. Note the URL it shows after deploy.

## Wire the Worker into the page

Set the `CF_WORKER_URL` environment variable to the Worker base URL (no trailing slash):

```bash
export CF_WORKER_URL=https://nasdaq-csv-proxy.<your-subdomain>.workers.dev
python3 main.py
```

The Python renderer injects it into the page as a `<meta name="nasdaq-worker-url">` tag, and the JS pushes `/fred`, `/stooq-ndq`, `/stooq-ixic` to the top of its source list. If the env var is unset, the page silently falls back to the public CORS proxies.

For GitHub Actions deploys: add `CF_WORKER_URL` as a repository variable (Settings → Secrets and variables → Actions → Variables), and the workflow forwards it to `build_static.py`.

## Verify

```bash
curl -i https://nasdaq-csv-proxy.<your-subdomain>.workers.dev/fred | head -20
```

You should see `access-control-allow-origin: *` and a CSV body starting with `observation_date,NASDAQCOM`.
