// Node-based smoke test for static/app.js.
// Verifies CSV parsing, date normalization, series build, and SVG render.
// We cannot test live fetch from the sandbox, so we feed a synthetic CSV.

const assert = require("assert");
const app = require("./static/app.js");

function makeFredCsv() {
  // Build a 31+ year daily series (1994-01-01 .. 2026-05-12) of weekdays only.
  // Closes: arithmetic ramp so percent-change math is deterministic.
  const lines = ["observation_date,NASDAQCOM"];
  const start = new Date(Date.UTC(1994, 0, 3)); // Monday
  const end = new Date(Date.UTC(2026, 4, 12));
  let close = 750.0;
  for (let d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) {
    const dow = d.getUTCDay();
    if (dow === 0 || dow === 6) continue;
    const y = d.getUTCFullYear();
    const m = String(d.getUTCMonth() + 1).padStart(2, "0");
    const day = String(d.getUTCDate()).padStart(2, "0");
    lines.push(`${y}-${m}-${day},${close.toFixed(2)}`);
    close += 1.5;
  }
  return lines.join("\n");
}

function makeStooqCsv() {
  // Stooq format: Date in YYYY-MM-DD with Open/High/Low/Close/Volume columns,
  // but some older exports use DD-MM-YYYY. Verify both.
  const lines = ["Date,Open,High,Low,Close,Volume"];
  const start = new Date(Date.UTC(1994, 0, 3));
  const end = new Date(Date.UTC(2026, 4, 12));
  let close = 750.0;
  for (let d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) {
    const dow = d.getUTCDay();
    if (dow === 0 || dow === 6) continue;
    const y = d.getUTCFullYear();
    const m = String(d.getUTCMonth() + 1).padStart(2, "0");
    const day = String(d.getUTCDate()).padStart(2, "0");
    lines.push(`${y}-${m}-${day},${close.toFixed(2)},${(close + 5).toFixed(2)},${(close - 3).toFixed(2)},${close.toFixed(2)},1000000`);
    close += 1.5;
  }
  return lines.join("\n");
}

function run(name, fn) {
  try {
    fn();
    console.log("  ok  " + name);
  } catch (e) {
    console.error("  FAIL " + name);
    console.error(e && e.stack ? e.stack : e);
    process.exitCode = 1;
  }
}

console.log("Pure-function smoke tests for static/app.js");

run("normalizeDate handles common formats", () => {
  assert.strictEqual(app.normalizeDate("2024-01-15"), "2024-01-15");
  assert.strictEqual(app.normalizeDate("15-01-2024"), "2024-01-15");
  assert.strictEqual(app.normalizeDate("15/01/2024"), "2024-01-15");
  assert.strictEqual(app.normalizeDate("20240115"), "2024-01-15");
  assert.strictEqual(app.normalizeDate("garbage"), null);
});

run("splitCsvLine handles quoted commas", () => {
  assert.deepStrictEqual(app.splitCsvLine('a,b,"c,d",e'), ["a", "b", "c,d", "e"]);
  assert.deepStrictEqual(app.splitCsvLine('"a,b",c'), ["a,b", "c"]);
});

run("parseCsv accepts a FRED-style CSV", () => {
  const csv = makeFredCsv();
  const rows = app.parseCsv(csv, "test-FRED");
  assert.ok(rows.length >= 6000, "row count: " + rows.length);
  assert.ok(rows[0][0] <= app.NETSCAPE_START);
  assert.ok(rows[rows.length - 1][0] >= app.CHATGPT_START);
});

run("parseCsv accepts a Stooq-style CSV", () => {
  const csv = makeStooqCsv();
  const rows = app.parseCsv(csv, "test-Stooq");
  assert.ok(rows.length >= 6000);
});

run("buildSeries computes percent change correctly", () => {
  const csv = makeFredCsv();
  const rows = app.parseCsv(csv, "test");
  const net = app.buildSeries(rows, "Netscape", app.NETSCAPE_START, app.NETSCAPE_DISPLAY_END);
  const ai = app.buildSeries(rows, "ChatGPT", app.CHATGPT_START, null);
  assert.ok(net.points.length > 100);
  assert.ok(ai.points.length > 100);
  assert.strictEqual(net.points[0].pct, 0);
  assert.strictEqual(ai.points[0].pct, 0);
  // First point's date should match start (or first trading day after).
  assert.ok(net.points[0].date >= app.NETSCAPE_START);
  assert.ok(ai.points[0].date >= app.CHATGPT_START);
  // Percent change must be (close/base - 1)*100.
  const expected = (net.points[10].close / net.baseClose - 1) * 100;
  assert.ok(Math.abs(net.points[10].pct - expected) < 1e-9);
});

run("renderSvg returns SVG markup with expected anchors", () => {
  const csv = makeFredCsv();
  const rows = app.parseCsv(csv, "test");
  const net = app.buildSeries(rows, "Netscape", app.NETSCAPE_START, app.NETSCAPE_DISPLAY_END);
  const ai = app.buildSeries(rows, "ChatGPT", app.CHATGPT_START, null);
  const out = app.renderSvg(net, ai);
  assert.ok(out.svg.startsWith("<svg"));
  assert.ok(out.svg.includes("</svg>"));
  assert.ok(out.svg.includes("Netscape"));
  assert.ok(out.svg.includes("ChatGPT"));
  assert.ok(out.svg.includes('<path d="M '));
  assert.strictEqual(out.latestAi.x, ai.points[ai.points.length - 1].x);
});

run("buildSources includes direct + proxied entries", () => {
  const srcs = app.buildSources("");
  assert.ok(srcs.length >= 6, "source count: " + srcs.length);
  assert.ok(srcs.some((s) => s.url.startsWith("https://fred.stlouisfed.org/")));
  assert.ok(srcs.some((s) => s.url.startsWith("https://stooq.com/")));
  assert.ok(srcs.some((s) => s.url.includes("allorigins.win")));
  assert.ok(srcs.some((s) => s.url.includes("codetabs.com")));
  assert.ok(srcs.some((s) => s.url.includes("corsproxy.io")));
  // No worker entries when worker URL is empty.
  assert.ok(!srcs.some((s) => s.name.includes("Cloudflare Worker")));
});

run("buildSources prepends Cloudflare Worker routes when configured", () => {
  const srcs = app.buildSources("https://nasdaq-csv-proxy.example.workers.dev");
  assert.strictEqual(srcs[0].url, "https://nasdaq-csv-proxy.example.workers.dev/fred");
  assert.strictEqual(srcs[1].url, "https://nasdaq-csv-proxy.example.workers.dev/stooq-ndq");
  assert.strictEqual(srcs[2].url, "https://nasdaq-csv-proxy.example.workers.dev/stooq-ixic");
  assert.ok(srcs.length >= 9);
  // Public proxies remain in chain as ultimate fallback.
  assert.ok(srcs.some((s) => s.url.includes("allorigins.win")));
});

run("buildSources strips trailing slash from worker URL", () => {
  // The renderer already strips it, but be defensive.
  const srcs = app.buildSources("https://nasdaq-csv-proxy.example.workers.dev/");
  // Even if a trailing slash slips through, ensure we don't get '//fred'.
  assert.ok(!srcs[0].url.includes("//fred"));
});

run("rejects HTML response", () => {
  assert.throws(() => app.parseCsv("<!doctype html><html>...</html>", "html"), /HTML/);
});

run("rejects too-few rows", () => {
  const csv = "observation_date,NASDAQCOM\n2024-01-02,15000\n2024-01-03,15050";
  assert.throws(() => app.parseCsv(csv, "tiny"), /rows|need/);
});

if (process.exitCode === 1) {
  console.error("\nFAILED");
  process.exit(1);
} else {
  console.log("\nAll tests passed.");
}
