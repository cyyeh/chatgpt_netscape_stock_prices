#!/usr/bin/env python3
"""
main.py

Static-shell + client-side CSV fetch version.

What this version does:
  1. Python renders a small HTML page that contains the chart shell, the
     static analysis text, and a piece of JavaScript.
  2. The browser fetches the Nasdaq Composite CSV at page load.
  3. The browser parses the CSV, computes both series, and renders the
     SVG chart and dashboard.
  4. Nothing is prebuilt on the server — every page load uses fresh data.

Usage:
  python3 main.py

Then open:
  http://127.0.0.1:8000/
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "runtime-fetch-2026-05-12"
ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = int(os.environ.get("PORT", "8000"))

NETSCAPE_START = "1994-12-19"
CHATGPT_START = "2022-11-30"
NETSCAPE_DISPLAY_END = "2000-03-10"

HTML_FILE = ROOT / "nasdaq_netscape_chatgpt_rendered.html"

# Sources tried by the browser. FRED is primary; Stooq is a CSV fallback.
CSV_SOURCES = [
    {
        "name": "FRED NASDAQCOM",
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM",
    },
    {
        "name": "Stooq ^NDQ",
        "url": "https://stooq.com/q/d/l/?s=%5Endq&i=d",
    },
    {
        "name": "Stooq ^IXIC",
        "url": "https://stooq.com/q/d/l/?s=%5Eixic&i=d",
    },
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def render_html() -> str:
    import json as _json

    sources_json = _json.dumps(CSV_SOURCES)
    return f'''<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nasdaq Netscape vs ChatGPT - runtime fetch</title>
  <style>
    :root {{ --bg:#0b1020; --panel:#ffffff; --text:#182033; --muted:#667085; --line:#e6e9f0; --blue:#2f69c8; --red:#e23b3b; --green:#10a46f; --yellow:#a86f00; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; background:linear-gradient(135deg,#07111f,#111827); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans TC","PingFang TC","Microsoft JhengHei",Arial,sans-serif; }}
    .wrap {{ width:min(1240px,calc(100vw - 32px)); margin:0 auto; padding:28px 0 40px; }}
    h1 {{ margin:0 0 8px; color:#fff; font-size:clamp(26px,3vw,42px); letter-spacing:-.035em; }}
    .sub {{ color:#c6d0e5; line-height:1.65; margin:0 0 18px; }}
    .grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px; margin-bottom:16px; }}
    @media (max-width:900px) {{ .grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} }}
    @media (max-width:560px) {{ .grid {{ grid-template-columns:1fr; }} }}
    .card, .chart, .note {{ background:var(--panel); border:1px solid var(--line); border-radius:18px; box-shadow:0 16px 42px rgba(0,0,0,.22); }}
    .card {{ padding:16px; }}
    .label {{ color:var(--muted); font-size:12px; margin-bottom:7px; }}
    .value {{ font-size:clamp(22px,2.4vw,32px); font-weight:850; letter-spacing:-.03em; }}
    .small {{ color:var(--muted); font-size:12px; line-height:1.45; margin-top:6px; }}
    .chart {{ padding:14px; overflow:hidden; min-height:380px; }}
    .chart .placeholder {{ display:flex; align-items:center; justify-content:center; min-height:340px; color:var(--muted); font-size:15px; }}
    .note {{ padding:15px 17px; margin-top:16px; line-height:1.7; color:#344054; }}
    code {{ background:#f2f4f7; padding:2px 5px; border-radius:6px; }}
    a {{ color:#175cd3; }}
    .warn {{ color:#8a6100; background:#fff7dc; border:1px solid #f4c145; border-radius:12px; padding:10px 12px; margin-bottom:12px; }}
    .err {{ color:#8a1f1f; background:#fdecec; border:1px solid #e23b3b; border-radius:12px; padding:10px 12px; margin-bottom:12px; }}
    table {{ border-collapse:collapse; width:100%; margin-top:8px; font-size:13px; }}
    td, th {{ border-bottom:1px solid #eaecf0; text-align:left; padding:7px 6px; }}
    th {{ color:#475467; }}
    .analysis {{ background:var(--panel); border:1px solid var(--line); border-radius:18px; box-shadow:0 16px 42px rgba(0,0,0,.22); padding:24px 28px; margin-top:16px; line-height:1.85; color:#344054; }}
    .analysis h2 {{ margin:0 0 12px; font-size:clamp(20px,2.2vw,26px); color:var(--text); font-weight:800; letter-spacing:-.02em; }}
    .analysis h3 {{ margin:26px 0 10px; font-size:clamp(17px,1.7vw,20px); color:var(--text); font-weight:700; }}
    .analysis p {{ margin:0 0 14px; }}
    .analysis ol {{ margin:0 0 14px; padding-left:26px; }}
    .analysis li {{ margin-bottom:10px; }}
    .analysis code {{ background:#f2f4f7; padding:2px 6px; border-radius:6px; font-size:13.5px; }}
    .analysis .conclusion {{ background:#f8faff; border-left:4px solid var(--blue); padding:14px 16px; border-radius:8px; margin:14px 0; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Nasdaq：Netscape vs ChatGPT 最新走勢</h1>

    <div id="status"></div>

    <section class="grid" id="cards">
      <div class="card"><div class="label">ChatGPT / AI 週期目前漲幅</div><div class="value" id="ai-pct" style="color:var(--red)">—</div><div class="small" id="ai-meta">載入中…</div></div>
      <div class="card"><div class="label">Netscape 同交易日漲幅</div><div class="value" id="net-pct" style="color:var(--blue)">—</div><div class="small" id="net-meta">載入中…</div></div>
      <div class="card"><div class="label">AI 週期 vs Netscape 差距</div><div class="value" id="gap-pct" style="color:var(--green)">—</div><div class="small" id="gap-meta">載入中…</div></div>
      <div class="card"><div class="label">CSV 最新日期</div><div class="value" id="latest-date">—</div><div class="small" id="latest-close">載入中…</div></div>
    </section>

    <section class="chart" id="chart">
      <div class="placeholder" id="chart-placeholder">下載 Nasdaq Composite CSV…</div>
    </section>

    <section class="analysis">
      <h2>這張圖在比較什麼？</h2>
      <p>這張圖的核心邏輯是：把 ChatGPT 視為這一輪 AI 平台週期的「Netscape 時刻」，然後比較兩個科技平台被大眾看見後，Nasdaq 的累計漲幅路徑。</p>
      <p>它不是在比較 OpenAI 和 Netscape 這兩家公司，也不是在比較產品本身，而是在比較「市場對一個新科技平台的定價反應」。</p>

      <h3>這張圖怎麼做出來的？</h3>
      <p>大概流程是：</p>
      <ol>
        <li><b>選兩個起點。</b>Netscape Navigator 1.0 在 1994 年 12 月推出；ChatGPT 則是 OpenAI 在 2022 年 11 月 30 日發表的研究預覽版。</li>
        <li><b>把起點當作 0%。</b>從起點之後，每個交易日計算 Nasdaq Composite 的累計漲幅：<br><code>累計漲幅 = 當日 Nasdaq 收盤價 ÷ 起始日 Nasdaq 收盤價 − 1</code></li>
        <li><b>用「第幾個交易日」對齊。</b>不是拿 1994 年直接比 2022 年，而是拿「Netscape 發布後第 1、2、3……767 個交易日」去比「ChatGPT 發布後第 1、2、3……767 個交易日」。</li>
        <li><b>圖上的重點。</b>作者想說的是：到了第 767 個交易日，ChatGPT 這一輪後的 Nasdaq 漲幅，和 Netscape 後同樣天數的 Nasdaq 漲幅很接近。藍線後面繼續往 1998、1999 年衝高，是在暗示「如果 AI 週期像當年的網路週期，後面可能還有泡沫式加速」。</li>
      </ol>
      <p>也就是說，這張圖背後的敘事是：1994 年 Netscape 讓網際網路變成可投資的主題；2022 年 ChatGPT 讓 AI 變成可投資的主題。</p>

      <h3>我覺得它有意義，但意義有限</h3>
      <p>我會把它看成一張<b>市場敘事圖</b>，不是一張預測圖。</p>
      <p>它有意義的地方在於，它提醒我們：重大科技平台轉換常常不是一兩季的行情，而可能變成好幾年的資本市場週期。網路時代如此，AI 也可能如此。Nasdaq Composite 是一個市值加權、包含 3,000 多檔 Nasdaq 上市普通股的指數，所以它常被拿來觀察成長股、科技股與風險偏好的變化。</p>
      <p>但它不能證明「AI 接下來一定複製 1998–1999 的走勢」。這裡有幾個大問題：</p>
      <p><b>第一，這是兩個樣本的類比，不是統計證據。</b>只拿 Netscape 和 ChatGPT 兩個事件比較，很容易有事後挑選的問題。市場上還有很多科技事件、產品發布、平台轉換，沒有被放進圖裡。</p>
      <p><b>第二，起算日非常敏感。</b>例如，FRED 的 Nasdaq Composite 資料顯示，2022 年 11 月 30 日 Nasdaq 收在 11,468.00，而 2025 年 12 月 19 日收在 23,307.62；如果用 ChatGPT 發布當天收盤作基準，累計漲幅和圖上的 111% 不會完全一樣。若改用發布前一日收盤價，結果又會接近很多。這代表這類圖的數字會受「用哪一天、哪個收盤價、是否包含發布當日」影響很大。</p>
      <p><b>第三，市場上漲不等於由 ChatGPT 單獨造成。</b>2022 年後的 Nasdaq 反彈，還牽涉利率預期、通膨降溫、企業獲利、半導體景氣、雲端資本支出、NVIDIA 與大型科技股估值重評等因素。1990 年代後半的 Nasdaq 也不是只因 Netscape，而是整個網際網路、PC、電信、IPO、資金環境共同推動。</p>
      <p><b>第四，藍線後半段其實也在提醒風險。</b>1990 年代的 Nasdaq 後來確實加速上漲，到 2000 年 3 月 10 日收在 5,048.62；但 2002 年 10 月 4 日已跌到 1,139.90。也就是說，同一條藍線既可以被解讀成「後面還有大行情」，也可以被解讀成「泡沫末段會很危險」。</p>

      <h3>我的結論</h3>
      <div class="conclusion"><p style="margin:0;">這張圖<b>有啟發性，但沒有預測力</b>。</p></div>
      <p>它真正有用的地方是告訴你：市場可能正在把 AI 當成類似 1990 年代網際網路的「平台級變革」來定價。這對理解資金為什麼願意給 AI、半導體、雲端、大型科技股高估值有幫助。</p>
      <p>但如果有人用這張圖推論「Nasdaq 接下來會像 1998–1999 那樣再暴漲」，那就太過度了。比較好的用法是把它當作一個提醒：AI 週期可能還沒結束，但越像 1990 年代後期，越要同時注意泡沫風險。</p>
      <p>我會更重視後續幾個指標：AI 相關公司的實際營收是否跟上資本支出、漲勢是否從少數巨頭擴散到更多公司、估值是否靠獲利而不是純粹靠題材支撐、以及市場是否開始出現 1999 年那種 IPO 狂熱與「只要沾 AI 就漲」的現象。</p>
    </section>

    <section class="note">
      <b>資料狀態：</b><span id="data-status">瀏覽器載入頁面時即時抓取 CSV，未做預先建構。</span>
      <div id="data-meta" class="small" style="margin-top:6px;"></div>
      <details>
        <summary>最新 5 筆 CSV 資料</summary>
        <table><thead><tr><th>date</th><th>NASDAQCOM close</th></tr></thead><tbody id="tail-rows"></tbody></table>
      </details>
    </section>
  </div>

  <script>
  (function() {{
    const VERSION = {VERSION!r};
    const NETSCAPE_START = {NETSCAPE_START!r};
    const CHATGPT_START = {CHATGPT_START!r};
    const NETSCAPE_DISPLAY_END = {NETSCAPE_DISPLAY_END!r};
    const MIN_REQUIRED_ROWS = 6000;
    const SOURCES = {sources_json};

    const $ = (id) => document.getElementById(id);

    function setStatus(kind, msg) {{
      const el = $("status");
      if (!msg) {{ el.innerHTML = ""; return; }}
      el.innerHTML = '<div class="' + kind + '">' + escapeHtml(msg) + '</div>';
    }}

    function escapeHtml(s) {{
      return String(s).replace(/[&<>"']/g, (c) => ({{"&":"&amp;","<":"&lt;",">":"&gt;","\\"":"&quot;","'":"&#39;"}})[c]);
    }}

    function fmtPct(v) {{
      if (v === null || v === undefined || !isFinite(v)) return "—";
      const sign = v >= 0 ? "+" : "";
      return sign + v.toFixed(2) + "%";
    }}

    function fmtNum(v) {{
      if (v === null || v === undefined || !isFinite(v)) return "—";
      return v.toLocaleString(undefined, {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
    }}

    function isDate(s) {{
      return typeof s === "string" && /^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(s);
    }}

    async function fetchSource(src) {{
      const res = await fetch(src.url, {{ cache: "no-store", redirect: "follow" }});
      if (!res.ok) throw new Error(src.name + ": HTTP " + res.status);
      const text = await res.text();
      if (!text || text.trim().startsWith("<")) throw new Error(src.name + ": empty or HTML response");
      return text;
    }}

    function parseCsv(text, sourceName) {{
      const lines = text.replace(/^\\uFEFF/, "").split(/\\r?\\n/).filter((l) => l.trim().length > 0);
      if (lines.length < 2) throw new Error(sourceName + ": no data lines");

      const headerCells = splitCsvLine(lines[0]).map((c) => c.trim().toLowerCase());
      let dateIdx = headerCells.indexOf("observation_date");
      if (dateIdx < 0) dateIdx = headerCells.indexOf("date");
      if (dateIdx < 0) dateIdx = headerCells.indexOf("time");

      let closeIdx = headerCells.indexOf("nasdaqcom");
      if (closeIdx < 0) closeIdx = headerCells.indexOf("close");
      if (closeIdx < 0) closeIdx = headerCells.indexOf("adj close");
      if (closeIdx < 0) closeIdx = headerCells.indexOf("adjclose");

      if (dateIdx < 0 || closeIdx < 0) {{
        throw new Error(sourceName + ": cannot find date/close columns in " + headerCells.join(","));
      }}

      const byDate = new Map();
      for (let i = 1; i < lines.length; i++) {{
        const cells = splitCsvLine(lines[i]);
        const date = (cells[dateIdx] || "").trim().replace(/^"|"$/g, "");
        const closeRaw = (cells[closeIdx] || "").trim().replace(/^"|"$/g, "").replace(/,/g, "");
        if (!isDate(date)) continue;
        if (!closeRaw || closeRaw === "." || /^(nan|none|null)$/i.test(closeRaw)) continue;
        const close = parseFloat(closeRaw);
        if (!isFinite(close) || close <= 0) continue;
        byDate.set(date, close);
      }}

      const rows = Array.from(byDate.entries()).sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0);
      if (rows.length < MIN_REQUIRED_ROWS) throw new Error(sourceName + ": only " + rows.length + " rows; need " + MIN_REQUIRED_ROWS);
      if (rows[0][0] > NETSCAPE_START) throw new Error(sourceName + ": starts at " + rows[0][0] + "; needs " + NETSCAPE_START);
      if (rows[rows.length - 1][0] < CHATGPT_START) throw new Error(sourceName + ": ends at " + rows[rows.length - 1][0] + "; needs after " + CHATGPT_START);
      return rows;
    }}

    function splitCsvLine(line) {{
      const out = [];
      let cur = "";
      let inQuotes = false;
      for (let i = 0; i < line.length; i++) {{
        const c = line[i];
        if (inQuotes) {{
          if (c === '"' && line[i + 1] === '"') {{ cur += '"'; i++; }}
          else if (c === '"') {{ inQuotes = false; }}
          else {{ cur += c; }}
        }} else {{
          if (c === ",") {{ out.push(cur); cur = ""; }}
          else if (c === '"') {{ inQuotes = true; }}
          else {{ cur += c; }}
        }}
      }}
      out.push(cur);
      return out;
    }}

    function findOnOrAfter(rows, date) {{
      let lo = 0, hi = rows.length - 1, ans = rows.length;
      while (lo <= hi) {{
        const mid = (lo + hi) >> 1;
        if (rows[mid][0] >= date) {{ ans = mid; hi = mid - 1; }}
        else {{ lo = mid + 1; }}
      }}
      if (ans >= rows.length) throw new Error("Cannot find trading day on or after " + date);
      return ans;
    }}

    function findOnOrBefore(rows, date) {{
      let lo = 0, hi = rows.length - 1, ans = -1;
      while (lo <= hi) {{
        const mid = (lo + hi) >> 1;
        if (rows[mid][0] <= date) {{ ans = mid; lo = mid + 1; }}
        else {{ hi = mid - 1; }}
      }}
      if (ans < 0) throw new Error("Cannot find trading day on or before " + date);
      return ans;
    }}

    function buildSeries(rows, label, startDate, endDate) {{
      const startIdx = findOnOrAfter(rows, startDate);
      const endIdx = endDate ? findOnOrBefore(rows, endDate) : rows.length - 1;
      if (endIdx <= startIdx) throw new Error("Invalid range for " + label);
      const baseClose = rows[startIdx][1];
      const points = [];
      for (let i = startIdx; i <= endIdx; i++) {{
        const [d, c] = rows[i];
        points.push({{ x: i - startIdx, date: d, close: c, pct: (c / baseClose - 1) * 100 }});
      }}
      return {{ label, startDate: rows[startIdx][0], endDate: points[points.length - 1].date, baseClose, points }};
    }}

    function niceStep(raw) {{
      if (raw <= 0 || !isFinite(raw)) return 1;
      const power = Math.pow(10, Math.floor(Math.log10(raw)));
      for (const m of [1, 2, 5, 10]) {{ if (raw <= m * power) return m * power; }}
      return 10 * power;
    }}

    function niceTicks(minV, maxV, target) {{
      if (minV === maxV) return [minV];
      const step = niceStep((maxV - minV) / Math.max(1, target));
      const start = Math.floor(minV / step) * step;
      const end = Math.ceil(maxV / step) * step;
      const ticks = [];
      let v = start;
      for (let i = 0; i < 200; i++) {{
        if (v > end + step * 0.5) break;
        ticks.push(Math.round(v * 1e10) / 1e10);
        v += step;
      }}
      return ticks;
    }}

    function svgPath(points, xs, ys) {{
      if (!points.length) return "";
      const parts = ["M " + xs(points[0].x).toFixed(2) + " " + ys(points[0].pct).toFixed(2)];
      for (let i = 1; i < points.length; i++) {{
        parts.push("L " + xs(points[i].x).toFixed(2) + " " + ys(points[i].pct).toFixed(2));
      }}
      return parts.join(" ");
    }}

    function renderSvg(net, ai) {{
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

      for (const tick of yTicks) {{
        const y = ys(tick);
        parts.push('<line x1="' + ml + '" y1="' + y.toFixed(2) + '" x2="' + (width - mr) + '" y2="' + y.toFixed(2) + '" stroke="' + grid + '" stroke-width="1"/>');
        parts.push('<text x="' + (ml - 12) + '" y="' + (y + 4).toFixed(2) + '" text-anchor="end" font-size="13" fill="' + muted + '">' + tick.toFixed(0) + '%</text>');
      }}
      for (const tick of xTicks) {{
        const x = xs(tick);
        parts.push('<line x1="' + x.toFixed(2) + '" y1="' + mt + '" x2="' + x.toFixed(2) + '" y2="' + (height - mb) + '" stroke="#eef1f6" stroke-width="1"/>');
        parts.push('<text x="' + x.toFixed(2) + '" y="' + (height - mb + 26) + '" text-anchor="middle" font-size="13" fill="' + muted + '">' + Math.round(tick) + '</text>');
      }}

      if (minY <= 0 && 0 <= maxY) {{
        const zy = ys(0);
        parts.push('<line x1="' + ml + '" y1="' + zy.toFixed(2) + '" x2="' + (width - mr) + '" y2="' + zy.toFixed(2) + '" stroke="#8792a8" stroke-width="1.4"/>');
      }}
      parts.push('<line x1="' + ml + '" y1="' + mt + '" x2="' + ml + '" y2="' + (height - mb) + '" stroke="#344054" stroke-width="1.2"/>');
      parts.push('<line x1="' + ml + '" y1="' + (height - mb) + '" x2="' + (width - mr) + '" y2="' + (height - mb) + '" stroke="#344054" stroke-width="1.2"/>');

      const markerX = xs(latestAi.x);
      parts.push('<line x1="' + markerX.toFixed(2) + '" y1="' + mt + '" x2="' + markerX.toFixed(2) + '" y2="' + (height - mb) + '" stroke="' + yellow + '" stroke-width="2" stroke-dasharray="8 8"/>');

      parts.push('<path d="' + svgPath(net.points, xs, ys) + '" fill="none" stroke="' + blue + '" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/>');
      parts.push('<path d="' + svgPath(ai.points, xs, ys) + '" fill="none" stroke="' + red + '" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>');

      function dot(p, color, lbl) {{
        const x = xs(p.x), y = ys(p.pct);
        parts.push('<circle cx="' + x.toFixed(2) + '" cy="' + y.toFixed(2) + '" r="5.5" fill="' + color + '" stroke="#ffffff" stroke-width="2"><title>' + escapeHtml(lbl) + ': ' + escapeHtml(p.date) + ' ' + fmtPct(p.pct) + '</title></circle>');
      }}
      if (sameNet) dot(sameNet, blue, "Netscape same trading day");
      dot(latestAi, red, "ChatGPT latest");

      const legendY = mt + 28;
      parts.push('<line x1="' + (ml + 18) + '" y1="' + legendY + '" x2="' + (ml + 58) + '" y2="' + legendY + '" stroke="' + blue + '" stroke-width="3"/>');
      parts.push('<text x="' + (ml + 66) + '" y="' + (legendY + 5) + '" font-size="15" fill="' + text + '">Netscape, ' + escapeHtml(net.startDate) + ': ' + (sameNet ? fmtPct(sameNet.pct) : "—") + ' through day ' + latestAi.x + '</text>');
      parts.push('<line x1="' + (ml + 18) + '" y1="' + (legendY + 28) + '" x2="' + (ml + 58) + '" y2="' + (legendY + 28) + '" stroke="' + red + '" stroke-width="4"/>');
      parts.push('<text x="' + (ml + 66) + '" y="' + (legendY + 33) + '" font-size="15" fill="' + text + '">ChatGPT, ' + escapeHtml(ai.startDate) + ': ' + fmtPct(latestAi.pct) + ' through day ' + latestAi.x + '</text>');

      parts.push('<text x="' + (width / 2) + '" y="' + (height - 20) + '" text-anchor="middle" font-size="15" fill="' + muted + '">發布後第 N 個交易日</text>');
      parts.push('<text x="22" y="' + (height / 2) + '" transform="rotate(-90 22 ' + (height / 2) + ')" text-anchor="middle" font-size="15" fill="' + muted + '">Nasdaq Composite 累計漲跌幅</text>');

      const annX = Math.min(width - mr - 210, markerX + 14);
      const annY = mt + 18;
      parts.push('<rect x="' + annX.toFixed(2) + '" y="' + annY.toFixed(2) + '" width="200" height="58" rx="10" fill="#fff7dc" stroke="#f4b000"/>');
      parts.push('<text x="' + (annX + 12).toFixed(2) + '" y="' + (annY + 23).toFixed(2) + '" font-size="13" font-weight="700" fill="#7a5300">目前 AI 週期</text>');
      parts.push('<text x="' + (annX + 12).toFixed(2) + '" y="' + (annY + 43).toFixed(2) + '" font-size="13" fill="#7a5300">第 ' + latestAi.x.toLocaleString() + ' 個交易日</text>');

      parts.push('</svg>');
      return {{ svg: parts.join("\\n"), latestAi, sameNet }};
    }}

    function updateCards(net, ai, latestAi, sameNet) {{
      $("ai-pct").textContent = fmtPct(latestAi.pct);
      $("ai-meta").textContent = ai.startDate + " → " + latestAi.date + "，第 " + latestAi.x.toLocaleString() + " 個交易日；起點 Nasdaq " + fmtNum(ai.baseClose);
      $("net-pct").textContent = sameNet ? fmtPct(sameNet.pct) : "—";
      $("net-meta").textContent = net.startDate + " → " + (sameNet ? sameNet.date : "—") + "，同樣第 " + latestAi.x.toLocaleString() + " 個交易日；起點 Nasdaq " + fmtNum(net.baseClose);
      const gap = sameNet ? latestAi.pct - sameNet.pct : null;
      $("gap-pct").textContent = gap === null ? "—" : fmtPct(gap);
      $("gap-meta").textContent = gap === null ? "—" : ("AI 目前 " + (gap >= 0 ? "高於" : "低於") + " Netscape 同期。");
    }}

    function updateDataNote(rows, sourceName, fetchedAt) {{
      const first = rows[0][0], last = rows[rows.length - 1][0];
      $("latest-date").textContent = last;
      $("latest-close").textContent = "最新 Nasdaq close：" + fmtNum(rows[rows.length - 1][1]);
      $("data-meta").innerHTML = "資料來源：<code>" + escapeHtml(sourceName) + "</code>；抓取時間 UTC：<code>" + escapeHtml(fetchedAt) + "</code>；資料範圍：<code>" + escapeHtml(first) + "</code> → <code>" + escapeHtml(last) + "</code>；筆數：<code>" + rows.length.toLocaleString() + "</code>。";
      const tail = rows.slice(-5);
      $("tail-rows").innerHTML = tail.map(([d, c]) => "<tr><td>" + escapeHtml(d) + "</td><td>" + fmtNum(c) + "</td></tr>").join("");
    }}

    async function main() {{
      const errors = [];
      for (const src of SOURCES) {{
        try {{
          $("chart-placeholder").textContent = "下載 " + src.name + "…";
          const text = await fetchSource(src);
          const rows = parseCsv(text, src.name);
          const net = buildSeries(rows, "Netscape", NETSCAPE_START, NETSCAPE_DISPLAY_END);
          const ai = buildSeries(rows, "ChatGPT", CHATGPT_START, null);
          const r = renderSvg(net, ai);
          $("chart").innerHTML = r.svg;
          updateCards(net, ai, r.latestAi, r.sameNet);
          updateDataNote(rows, src.name, new Date().toISOString().replace(/\\.\\d+Z$/, "Z"));
          setStatus("warn", "");
          return;
        }} catch (e) {{
          errors.push(src.name + ": " + (e && e.message ? e.message : e));
        }}
      }}
      $("chart").innerHTML = '<div class="placeholder">無法載入 CSV。</div>';
      setStatus("err", "全部 CSV 來源失敗：" + errors.join(" | "));
    }}

    main();
  }})();
  </script>
</body>
</html>'''


class StaticHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        if self.path.startswith("/.well-known/") or self.path == "/favicon.ico":
            return
        super().log_message(fmt, *args)

    def send_no_content(self) -> None:
        self.send_response(204)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/favicon.ico" or path.startswith("/.well-known/"):
            self.send_no_content()
            return

        if path not in {"/", "/index.html", f"/{HTML_FILE.name}"}:
            body = f"Not found: {path}\n".encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        page = render_html().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(page)


def choose_port() -> int:
    if len(sys.argv) >= 2:
        try:
            return int(sys.argv[1])
        except ValueError:
            print(f"Invalid port: {sys.argv[1]!r}", file=sys.stderr)
            sys.exit(2)
    return DEFAULT_PORT


def main() -> None:
    port = choose_port()
    server = ThreadingHTTPServer(("127.0.0.1", port), StaticHandler)
    print("Nasdaq runtime-fetch server is running.")
    print(f"Version: {VERSION}")
    print(f"Open:    http://127.0.0.1:{port}/")
    print(f"Started: {now_iso()}")
    print("Stop:    Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
