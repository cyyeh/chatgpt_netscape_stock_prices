#!/usr/bin/env python3
"""
main.py

Downloads the Nasdaq Composite CSV at startup and serves it from the same
origin as the HTML shell. The browser parses it client-side and renders
the chart without depending on third-party CORS proxies.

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

from nasdaq_data import download_nasdaq_csv

VERSION = "same-origin-data-2026-08-20"
ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = int(os.environ.get("PORT", "8000"))
APP_JS = ROOT / "static" / "app.js"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def render_html() -> str:
    app_js = APP_JS.read_text(encoding="utf-8")
    return f'''<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nasdaq Netscape vs ChatGPT</title>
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
    .err {{ color:#8a1f1f; background:#fdecec; border:1px solid #e23b3b; border-radius:12px; padding:10px 12px; margin-bottom:12px; word-break:break-word; }}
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
      <div class="placeholder" id="chart-placeholder">載入 Nasdaq Composite CSV…</div>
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
      <b>資料狀態：</b><span id="data-status">CSV 由伺服器端向 FRED 抓取，再從本站同網域提供給瀏覽器，避免第三方 CORS proxy 失效。</span>
      <div id="data-meta" class="small" style="margin-top:6px;"></div>
      <details>
        <summary>最新 5 筆 CSV 資料</summary>
        <table><thead><tr><th>date</th><th>NASDAQCOM close</th></tr></thead><tbody id="tail-rows"></tbody></table>
      </details>
    </section>
  </div>

  <script>
{app_js}
  </script>
</body>
</html>'''


class StaticHandler(BaseHTTPRequestHandler):
    csv_bytes = b""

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

        if path == "/app.js":
            body = APP_JS.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/nasdaqcom.csv":
            body = self.csv_bytes
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path in {"/", "/index.html"}:
            page = render_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(page)
            return

        body = f"Not found: {path}\n".encode("utf-8")
        self.send_response(404)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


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
    print("Downloading and validating FRED NASDAQCOM CSV...")
    StaticHandler.csv_bytes = download_nasdaq_csv()
    server = ThreadingHTTPServer(("127.0.0.1", port), StaticHandler)
    print("Nasdaq same-origin data server is running.")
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
