// Pure data + render logic for the Nasdaq Netscape vs ChatGPT page.
// Works in the browser (uses fetch + DOM) and in Node (for unit tests).

(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (typeof window !== "undefined") {
    root.NasdaqApp = api;
  }
})(typeof self !== "undefined" ? self : this, function () {

  const NETSCAPE_START = "1994-12-19";
  const CHATGPT_START = "2022-11-30";
  const NETSCAPE_DISPLAY_END = "2000-03-10";
  const MIN_REQUIRED_ROWS = 6000;

  function readWorkerUrl() {
    if (typeof document === "undefined") return "";
    const meta = document.querySelector('meta[name="nasdaq-worker-url"]');
    return meta && meta.content ? meta.content.trim().replace(/\/$/, "") : "";
  }

  function buildSources(workerUrl) {
    const fred = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM";
    const stooqNdq = "https://stooq.com/q/d/l/?s=^ndq&i=d";
    const stooqIxic = "https://stooq.com/q/d/l/?s=^ixic&i=d";
    const enc = encodeURIComponent;
    const list = [];

    const wk = workerUrl ? String(workerUrl).trim().replace(/\/+$/, "") : "";
    if (wk) {
      list.push({ name: "Cloudflare Worker /fred", url: wk + "/fred" });
      list.push({ name: "Cloudflare Worker /stooq-ndq", url: wk + "/stooq-ndq" });
      list.push({ name: "Cloudflare Worker /stooq-ixic", url: wk + "/stooq-ixic" });
    }

    list.push({ name: "FRED NASDAQCOM (direct)", url: fred });
    list.push({ name: "Stooq ^NDQ (direct)", url: stooqNdq });
    list.push({ name: "FRED via api.allorigins.win", url: "https://api.allorigins.win/raw?url=" + enc(fred) });
    list.push({ name: "FRED via api.codetabs.com", url: "https://api.codetabs.com/v1/proxy?quest=" + enc(fred) });
    list.push({ name: "FRED via corsproxy.io", url: "https://corsproxy.io/?" + enc(fred) });
    list.push({ name: "Stooq ^NDQ via api.allorigins.win", url: "https://api.allorigins.win/raw?url=" + enc(stooqNdq) });
    list.push({ name: "Stooq ^NDQ via api.codetabs.com", url: "https://api.codetabs.com/v1/proxy?quest=" + enc(stooqNdq) });
    list.push({ name: "Stooq ^IXIC via api.allorigins.win", url: "https://api.allorigins.win/raw?url=" + enc(stooqIxic) });
    list.push({ name: "Stooq ^IXIC via api.codetabs.com", url: "https://api.codetabs.com/v1/proxy?quest=" + enc(stooqIxic) });
    return list;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]));
  }

  function fmtPct(v) {
    if (v === null || v === undefined || !isFinite(v)) return "—";
    return (v >= 0 ? "+" : "") + v.toFixed(2) + "%";
  }

  function fmtNum(v) {
    if (v === null || v === undefined || !isFinite(v)) return "—";
    return v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function isDate(s) {
    return typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s);
  }

  function splitCsvLine(line) {
    const out = [];
    let cur = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (inQuotes) {
        if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; }
        else if (c === '"') { inQuotes = false; }
        else { cur += c; }
      } else {
        if (c === ",") { out.push(cur); cur = ""; }
        else if (c === '"') { inQuotes = true; }
        else { cur += c; }
      }
    }
    out.push(cur);
    return out;
  }

  // Stooq returns DD-MM-YYYY or DD/MM/YYYY or YYYY-MM-DD. Normalize to YYYY-MM-DD.
  function normalizeDate(s) {
    s = String(s || "").trim().replace(/^"|"$/g, "");
    if (!s) return null;
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    let m = s.match(/^(\d{2})[-\/](\d{2})[-\/](\d{4})$/);
    if (m) return m[3] + "-" + m[2] + "-" + m[1];
    m = s.match(/^(\d{4})(\d{2})(\d{2})$/);
    if (m) return m[1] + "-" + m[2] + "-" + m[3];
    return null;
  }

  function parseCsv(text, sourceName) {
    if (!text) throw new Error(sourceName + ": empty response");
    text = text.replace(/^﻿/, "").trim();
    if (text.startsWith("<")) throw new Error(sourceName + ": HTML response, not CSV");

    const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
    if (lines.length < 2) throw new Error(sourceName + ": no data lines");

    const header = splitCsvLine(lines[0]).map((c) => c.trim().toLowerCase());
    let dateIdx = header.indexOf("observation_date");
    if (dateIdx < 0) dateIdx = header.indexOf("date");
    if (dateIdx < 0) dateIdx = header.indexOf("time");

    let closeIdx = header.indexOf("nasdaqcom");
    if (closeIdx < 0) closeIdx = header.indexOf("close");
    if (closeIdx < 0) closeIdx = header.indexOf("adj close");
    if (closeIdx < 0) closeIdx = header.indexOf("adjclose");

    if (dateIdx < 0 || closeIdx < 0) {
      throw new Error(sourceName + ": cannot find date/close in [" + header.join(",") + "]");
    }

    const byDate = new Map();
    for (let i = 1; i < lines.length; i++) {
      const cells = splitCsvLine(lines[i]);
      const date = normalizeDate(cells[dateIdx]);
      const raw = (cells[closeIdx] || "").trim().replace(/^"|"$/g, "").replace(/,/g, "");
      if (!date) continue;
      if (!raw || raw === "." || /^(nan|none|null)$/i.test(raw)) continue;
      const close = parseFloat(raw);
      if (!isFinite(close) || close <= 0) continue;
      byDate.set(date, close);
    }

    const rows = Array.from(byDate.entries()).sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);
    if (rows.length < MIN_REQUIRED_ROWS) throw new Error(sourceName + ": only " + rows.length + " rows; need " + MIN_REQUIRED_ROWS);
    if (rows[0][0] > NETSCAPE_START) throw new Error(sourceName + ": starts " + rows[0][0] + ", need " + NETSCAPE_START);
    if (rows[rows.length - 1][0] < CHATGPT_START) throw new Error(sourceName + ": ends " + rows[rows.length - 1][0] + ", need after " + CHATGPT_START);
    return rows;
  }

  function findOnOrAfter(rows, date) {
    let lo = 0, hi = rows.length - 1, ans = rows.length;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid][0] >= date) { ans = mid; hi = mid - 1; } else { lo = mid + 1; }
    }
    if (ans >= rows.length) throw new Error("No trading day on or after " + date);
    return ans;
  }

  function findOnOrBefore(rows, date) {
    let lo = 0, hi = rows.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (rows[mid][0] <= date) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
    }
    if (ans < 0) throw new Error("No trading day on or before " + date);
    return ans;
  }

  function buildSeries(rows, label, startDate, endDate) {
    const startIdx = findOnOrAfter(rows, startDate);
    const endIdx = endDate ? findOnOrBefore(rows, endDate) : rows.length - 1;
    if (endIdx <= startIdx) throw new Error("Invalid range for " + label);
    const baseClose = rows[startIdx][1];
    const points = [];
    for (let i = startIdx; i <= endIdx; i++) {
      const [d, c] = rows[i];
      points.push({ x: i - startIdx, date: d, close: c, pct: (c / baseClose - 1) * 100 });
    }
    return { label, startDate: rows[startIdx][0], endDate: points[points.length - 1].date, baseClose, points };
  }

  function niceStep(raw) {
    if (raw <= 0 || !isFinite(raw)) return 1;
    const power = Math.pow(10, Math.floor(Math.log10(raw)));
    for (const m of [1, 2, 5, 10]) { if (raw <= m * power) return m * power; }
    return 10 * power;
  }

  function niceTicks(minV, maxV, target) {
    if (minV === maxV) return [minV];
    const step = niceStep((maxV - minV) / Math.max(1, target));
    const start = Math.floor(minV / step) * step;
    const end = Math.ceil(maxV / step) * step;
    const ticks = [];
    let v = start;
    for (let i = 0; i < 200; i++) {
      if (v > end + step * 0.5) break;
      ticks.push(Math.round(v * 1e10) / 1e10);
      v += step;
    }
    return ticks;
  }

  function svgPath(points, xs, ys) {
    if (!points.length) return "";
    const parts = ["M " + xs(points[0].x).toFixed(2) + " " + ys(points[0].pct).toFixed(2)];
    for (let i = 1; i < points.length; i++) {
      parts.push("L " + xs(points[i].x).toFixed(2) + " " + ys(points[i].pct).toFixed(2));
    }
    return parts.join(" ");
  }

  function renderSvg(net, ai) {
    const width = 1280, height = 680;
    const ml = 82, mr = 38, mt = 44, mb = 76;
    const plotW = width - ml - mr;
    const plotH = height - mt - mb;

    const latestAi = ai.points[ai.points.length - 1];
    const netByX = new Map(net.points.map((p) => [p.x, p]));
    const sameNet = netByX.get(latestAi.x) || null;

    const maxX = Math.max(net.points[net.points.length - 1].x, latestAi.x);
    const allPcts = net.points.map((p) => p.pct).concat(ai.points.map((p) => p.pct)).concat([0]);
    let minY = Math.min.apply(null, allPcts);
    let maxY = Math.max.apply(null, allPcts);
    const pad = Math.max(8, (maxY - minY) * 0.08);
    minY -= pad; maxY += pad;

    const yTicks = niceTicks(minY, maxY, 7);
    const xTicks = niceTicks(0, maxX, 9).filter((t) => t >= 0 && t <= maxX);

    const xs = (x) => ml + (x / Math.max(1, maxX)) * plotW;
    const ys = (y) => mt + (1 - (y - minY) / Math.max(1e-9, maxY - minY)) * plotH;

    const blue = "#2f69c8", red = "#e23b3b", yellow = "#f4b000";
    const grid = "#d7dce8", text = "#1d2433", muted = "#667085";
    const parts = [];

    parts.push('<svg viewBox="0 0 ' + width + ' ' + height + '" width="100%" role="img" aria-label="Nasdaq chart">');
    parts.push('<rect x="0" y="0" width="100%" height="100%" fill="#ffffff" rx="16"/>');
    parts.push('<text x="' + (width / 2) + '" y="26" text-anchor="middle" font-size="22" font-weight="800" fill="' + text + '">Nasdaq % Change After Release of Netscape vs. Release of ChatGPT</text>');

    for (const tick of yTicks) {
      const y = ys(tick);
      parts.push('<line x1="' + ml + '" y1="' + y.toFixed(2) + '" x2="' + (width - mr) + '" y2="' + y.toFixed(2) + '" stroke="' + grid + '" stroke-width="1"/>');
      parts.push('<text x="' + (ml - 12) + '" y="' + (y + 4).toFixed(2) + '" text-anchor="end" font-size="13" fill="' + muted + '">' + tick.toFixed(0) + '%</text>');
    }
    for (const tick of xTicks) {
      const x = xs(tick);
      parts.push('<line x1="' + x.toFixed(2) + '" y1="' + mt + '" x2="' + x.toFixed(2) + '" y2="' + (height - mb) + '" stroke="#eef1f6" stroke-width="1"/>');
      parts.push('<text x="' + x.toFixed(2) + '" y="' + (height - mb + 26) + '" text-anchor="middle" font-size="13" fill="' + muted + '">' + Math.round(tick) + '</text>');
    }

    if (minY <= 0 && 0 <= maxY) {
      const zy = ys(0);
      parts.push('<line x1="' + ml + '" y1="' + zy.toFixed(2) + '" x2="' + (width - mr) + '" y2="' + zy.toFixed(2) + '" stroke="#8792a8" stroke-width="1.4"/>');
    }
    parts.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (height - mb) + '" stroke="#344054" stroke-width="1.2"/>');
    parts.push('<line x1="' + ml + '" y1="' + (height - mb) + '" x2="' + (width - mr) + '" y2="' + (height - mb) + '" stroke="#344054" stroke-width="1.2"/>');

    const markerX = xs(latestAi.x);
    parts.push('<line x1="' + markerX.toFixed(2) + '" y1="' + mt + '" x2="' + markerX.toFixed(2) + '" y2="' + (height - mb) + '" stroke="' + yellow + '" stroke-width="2" stroke-dasharray="8 8"/>');

    parts.push('<path d="' + svgPath(net.points, xs, ys) + '" fill="none" stroke="' + blue + '" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/>');
    parts.push('<path d="' + svgPath(ai.points, xs, ys) + '" fill="none" stroke="' + red + '" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>');

    function dot(p, color, lbl) {
      const x = xs(p.x), y = ys(p.pct);
      parts.push('<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="5.5" fill="' + color + '" stroke="#ffffff" stroke-width="2"><title>' + escapeHtml(lbl) + ": " + escapeHtml(p.date) + " " + fmtPct(p.pct) + '</title></circle>');
    }
    if (sameNet) dot(sameNet, blue, "Netscape same trading day");
    dot(latestAi, red, "ChatGPT latest");

    const legendY = mt + 28;
    parts.push('<line x1="' + (ml + 18) + '" y1="' + legendY + '" x2="' + (ml + 58) + '" y2="' + legendY + '" stroke="' + blue + '" stroke-width="3"/>');
    parts.push('<text x="' + (ml + 66) + '" y="' + (legendY + 5) + '" font-size="15" fill="' + text + '">Netscape, ' + escapeHtml(net.startDate) + ": " + (sameNet ? fmtPct(sameNet.pct) : "—") + " through day " + latestAi.x + '</text>');
    parts.push('<line x1="' + (ml + 18) + '" y1="' + (legendY + 28) + '" x2="' + (ml + 58) + '" y2="' + (legendY + 28) + '" stroke="' + red + '" stroke-width="4"/>');
    parts.push('<text x="' + (ml + 66) + '" y="' + (legendY + 33) + '" font-size="15" fill="' + text + '">ChatGPT, ' + escapeHtml(ai.startDate) + ": " + fmtPct(latestAi.pct) + " through day " + latestAi.x + '</text>');

    parts.push('<text x="' + (width / 2) + '" y="' + (height - 20) + '" text-anchor="middle" font-size="15" fill="' + muted + '">發布後第 N 個交易日</text>');
    parts.push('<text x="22" y="' + (height / 2) + '" transform="rotate(-90 22 ' + (height / 2) + ')" text-anchor="middle" font-size="15" fill="' + muted + '">Nasdaq Composite 累計漲跌幅</text>');

    const annX = Math.min(width - mr - 210, markerX + 14);
    const annY = mt + 18;
    parts.push('<rect x="' + annX.toFixed(2) + '" y="' + annY.toFixed(2) + '" width="200" height="58" rx="10" fill="#fff7dc" stroke="#f4b000"/>');
    parts.push('<text x="' + (annX + 12).toFixed(2) + '" y="' + (annY + 23).toFixed(2) + '" font-size="13" font-weight="700" fill="#7a5300">目前 AI 週期</text>');
    parts.push('<text x="' + (annX + 12).toFixed(2) + '" y="' + (annY + 43).toFixed(2) + '" font-size="13" fill="#7a5300">第 ' + latestAi.x.toLocaleString() + " 個交易日</text>");

    parts.push("</svg>");
    return { svg: parts.join("\n"), latestAi, sameNet };
  }

  async function fetchWithTimeout(url, ms) {
    const ctrl = (typeof AbortController !== "undefined") ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), ms) : null;
    try {
      const res = await fetch(url, { cache: "no-store", redirect: "follow", signal: ctrl ? ctrl.signal : undefined });
      if (!res.ok) throw new Error("HTTP " + res.status);
      return await res.text();
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  async function loadFromAnySource(sources, onStatus) {
    const errors = [];
    for (const src of sources) {
      if (onStatus) onStatus(src);
      try {
        const text = await fetchWithTimeout(src.url, 20000);
        const rows = parseCsv(text, src.name);
        return { rows, source: src };
      } catch (e) {
        errors.push(src.name + ": " + (e && e.message ? e.message : String(e)));
      }
    }
    const err = new Error("All sources failed: " + errors.join(" | "));
    err.attempts = errors;
    throw err;
  }

  function bootstrap() {
    const $ = (id) => document.getElementById(id);

    function setStatus(kind, msg) {
      const el = $("status");
      if (!el) return;
      el.innerHTML = msg ? '<div class="' + kind + '">' + escapeHtml(msg) + "</div>" : "";
    }

    function updateCards(net, ai, latestAi, sameNet) {
      $("ai-pct").textContent = fmtPct(latestAi.pct);
      $("ai-meta").textContent = ai.startDate + " → " + latestAi.date + "，第 " + latestAi.x.toLocaleString() + " 個交易日；起點 Nasdaq " + fmtNum(ai.baseClose);
      $("net-pct").textContent = sameNet ? fmtPct(sameNet.pct) : "—";
      $("net-meta").textContent = net.startDate + " → " + (sameNet ? sameNet.date : "—") + "，同樣第 " + latestAi.x.toLocaleString() + " 個交易日；起點 Nasdaq " + fmtNum(net.baseClose);
      const gap = sameNet ? latestAi.pct - sameNet.pct : null;
      $("gap-pct").textContent = gap === null ? "—" : fmtPct(gap);
      $("gap-meta").textContent = gap === null ? "—" : ("AI 目前 " + (gap >= 0 ? "高於" : "低於") + " Netscape 同期。");
    }

    function updateDataNote(rows, sourceName, fetchedAt) {
      const first = rows[0][0], last = rows[rows.length - 1][0];
      $("latest-date").textContent = last;
      $("latest-close").textContent = "最新 Nasdaq close：" + fmtNum(rows[rows.length - 1][1]);
      $("data-meta").innerHTML =
        "資料來源：<code>" + escapeHtml(sourceName) + "</code>；抓取時間 UTC：<code>" + escapeHtml(fetchedAt) +
        "</code>；資料範圍：<code>" + escapeHtml(first) + "</code> → <code>" + escapeHtml(last) +
        "</code>；筆數：<code>" + rows.length.toLocaleString() + "</code>。";
      const tail = rows.slice(-5);
      $("tail-rows").innerHTML = tail.map(([d, c]) => "<tr><td>" + escapeHtml(d) + "</td><td>" + fmtNum(c) + "</td></tr>").join("");
    }

    async function run() {
      const sources = buildSources(readWorkerUrl());
      try {
        const { rows, source } = await loadFromAnySource(sources, (src) => {
          const ph = $("chart-placeholder");
          if (ph) ph.textContent = "下載 " + src.name + " …";
        });
        const net = buildSeries(rows, "Netscape", NETSCAPE_START, NETSCAPE_DISPLAY_END);
        const ai = buildSeries(rows, "ChatGPT", CHATGPT_START, null);
        const r = renderSvg(net, ai);
        $("chart").innerHTML = r.svg;
        updateCards(net, ai, r.latestAi, r.sameNet);
        updateDataNote(rows, source.name, new Date().toISOString().replace(/\.\d+Z$/, "Z"));
        setStatus("warn", "");
      } catch (e) {
        const chart = $("chart");
        if (chart) chart.innerHTML = '<div class="placeholder">無法載入 CSV。</div>';
        setStatus("err", "全部 CSV 來源失敗：" + ((e.attempts || []).join(" | ") || e.message));
      }
    }

    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", run);
    } else {
      run();
    }
  }

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    bootstrap();
  }

  return {
    NETSCAPE_START,
    CHATGPT_START,
    NETSCAPE_DISPLAY_END,
    MIN_REQUIRED_ROWS,
    readWorkerUrl,
    buildSources,
    parseCsv,
    splitCsvLine,
    normalizeDate,
    findOnOrAfter,
    findOnOrBefore,
    buildSeries,
    niceStep,
    niceTicks,
    svgPath,
    renderSvg,
    fmtPct,
    fmtNum,
    escapeHtml,
  };
});
