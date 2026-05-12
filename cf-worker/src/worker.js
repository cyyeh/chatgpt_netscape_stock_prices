// Cloudflare Worker: CORS-enabled proxy for Nasdaq Composite CSVs.
//
// Routes (GET):
//   /              health/text listing
//   /healthz       same
//   /fred          FRED NASDAQCOM CSV
//   /stooq-ndq     Stooq ^NDQ CSV
//   /stooq-ixic    Stooq ^IXIC CSV
//
// Cached at the edge for 1 hour (FRED publishes once per business day).
// No open-proxy semantics: only the three URLs above are reachable.

const ROUTES = {
  "/fred": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM",
  "/stooq-ndq": "https://stooq.com/q/d/l/?s=^ndq&i=d",
  "/stooq-ixic": "https://stooq.com/q/d/l/?s=^ixic&i=d",
};

const CACHE_SECONDS = 3600;

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type",
  "Access-Control-Max-Age": "86400",
  "Vary": "Origin",
};

function withCors(response, extra) {
  const headers = new Headers(response.headers);
  for (const [k, v] of Object.entries(CORS)) headers.set(k, v);
  if (extra) for (const [k, v] of Object.entries(extra)) headers.set(k, v);
  return new Response(response.body, { status: response.status, headers });
}

async function handleProxy(request, ctx, target) {
  const cache = caches.default;
  const cacheKey = new Request(request.url, { method: "GET" });
  const cached = await cache.match(cacheKey);
  if (cached) return withCors(cached, { "X-Cache": "HIT" });

  let upstream;
  try {
    upstream = await fetch(target, {
      headers: {
        "User-Agent": "Mozilla/5.0 nasdaq-csv-proxy/1.0",
        "Accept": "text/csv,text/plain,*/*;q=0.8",
      },
      cf: { cacheTtl: CACHE_SECONDS, cacheEverything: true },
    });
  } catch (e) {
    return new Response("Upstream fetch failed: " + (e && e.message ? e.message : e), {
      status: 502,
      headers: { ...CORS, "Content-Type": "text/plain; charset=utf-8" },
    });
  }

  if (!upstream.ok) {
    return new Response("Upstream HTTP " + upstream.status, {
      status: 502,
      headers: { ...CORS, "Content-Type": "text/plain; charset=utf-8" },
    });
  }

  const body = await upstream.text();
  if (!body || body.trimStart().startsWith("<")) {
    return new Response("Upstream returned HTML, not CSV", {
      status: 502,
      headers: { ...CORS, "Content-Type": "text/plain; charset=utf-8" },
    });
  }

  const response = new Response(body, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Cache-Control": "public, max-age=" + CACHE_SECONDS,
      ...CORS,
      "X-Cache": "MISS",
    },
  });
  ctx.waitUntil(cache.put(cacheKey, response.clone()));
  return response;
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }
    if (request.method !== "GET") {
      return new Response("Method not allowed", {
        status: 405,
        headers: { ...CORS, "Allow": "GET, OPTIONS" },
      });
    }

    if (url.pathname === "/" || url.pathname === "/healthz") {
      const body =
        "Nasdaq CSV proxy\nRoutes:\n" +
        Object.keys(ROUTES).map((p) => "  GET " + p).join("\n") + "\n";
      return new Response(body, {
        status: 200,
        headers: { ...CORS, "Content-Type": "text/plain; charset=utf-8" },
      });
    }

    const target = ROUTES[url.pathname];
    if (!target) {
      return new Response("Not found", {
        status: 404,
        headers: { ...CORS, "Content-Type": "text/plain; charset=utf-8" },
      });
    }

    return handleProxy(request, ctx, target);
  },
};
