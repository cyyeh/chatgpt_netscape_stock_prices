#!/usr/bin/env python3
"""
main.py

Startup-download + server-side render version.

What this version does:
  1. When you start the server, Python downloads the Nasdaq Composite CSV once using curl first.
  2. Python immediately parses the CSV and computes both series.
  3. Python renders a static HTML page with an inline SVG chart.
  4. The browser never fetches FRED / Stooq / Yahoo / any external API.

Usage:
  python3 main.py

Then open:
  http://127.0.0.1:8000/

To refresh the data:
  Stop the server with Ctrl+C, then run this script again.
"""

from __future__ import annotations

import csv
import html
import io
import json
import math
import mimetypes
import os
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from http.client import BadStatusLine, HTTPException, IncompleteRead, RemoteDisconnected
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

VERSION = "startup-render-curlfirst-ipv4-2026-05-12"
ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = int(os.environ.get("PORT", "8000"))

SERIES_ID = "NASDAQCOM"
NETSCAPE_START = "1994-12-19"       # matches the date used in the Bespoke screenshot
CHATGPT_START = "2022-11-30"        # ChatGPT research preview release date
NETSCAPE_DISPLAY_END = "2000-03-10" # Nasdaq dot-com peak day; gives historical context

CSV_FILE = ROOT / "nasdaqcom_downloaded_at_startup.csv"
META_FILE = ROOT / "nasdaq_startup_render_meta.json"
HTML_FILE = ROOT / "nasdaq_netscape_chatgpt_rendered.html"

# FRED is primary. Stooq is a CSV fallback only if FRED is temporarily unavailable.
CSV_SOURCES = [
    {
        "name": "FRED NASDAQCOM graph CSV",
        "url": "https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM",
        "referer": "https://fred.stlouisfed.org/series/NASDAQCOM",
    },
    {
        "name": "Stooq Nasdaq Composite CSV (^NDQ)",
        "url": "https://stooq.com/q/d/l/?s=%5Endq&i=d",
        "referer": "https://stooq.com/",
    },
    {
        "name": "Stooq Nasdaq Composite CSV (^IXIC)",
        "url": "https://stooq.com/q/d/l/?s=%5Eixic&i=d",
        "referer": "https://stooq.com/",
    },
]

MIN_REQUIRED_ROWS = 6000
REQUIRED_START_ON_OR_BEFORE = NETSCAPE_START
REQUIRED_END_ON_OR_AFTER = CHATGPT_START

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 nasdaq-startup-render-v2"
)

NETWORK_EXCEPTIONS = (
    HTTPError,
    URLError,
    TimeoutError,
    RemoteDisconnected,
    IncompleteRead,
    BadStatusLine,
    HTTPException,
    ConnectionError,
    socket.timeout,
    ssl.SSLError,
    OSError,
)


class DownloadError(RuntimeError):
    pass


@dataclass(frozen=True)
class Point:
    x: int
    date: str
    close: float
    pct: float


@dataclass(frozen=True)
class Series:
    label: str
    start_date: str
    end_date: str
    base_close: float
    points: list[Point]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def e(text: object) -> str:
    return html.escape(str(text), quote=True)


def is_date(text: str) -> bool:
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def to_float(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text == "." or text.lower() in {"nan", "none", "null"}:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def request_headers(referer: str | None = None) -> dict[str, str]:
    h = {
        "User-Agent": BROWSER_UA,
        "Accept": "text/csv,text/plain,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,zh-TW;q=0.8",
        "Accept-Encoding": "identity",
        "Connection": "close",
    }
    if referer:
        h["Referer"] = referer
    return h


def decode_response(body: bytes) -> str:
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return body.decode("latin-1", errors="replace")


def fetch_with_urllib(url: str, name: str, referer: str | None) -> bytes:
    request = Request(url, headers=request_headers(referer))
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as exc:
        raise DownloadError(f"{name}: HTTP {exc.code} {exc.reason}") from exc
    except NETWORK_EXCEPTIONS as exc:
        raise DownloadError(f"{name}: urllib {type(exc).__name__}: {exc}") from exc


def fetch_with_curl(url: str, name: str, referer: str | None) -> bytes:
    """
    Primary downloader. This intentionally mirrors the command that worked
    on the user's Mac:

      curl -4 -L --http1.1 --connect-timeout 10 --max-time 60 URL -o file

    Important differences from the previous version:
      - curl is tried FIRST, not after urllib timeouts.
      - IPv4 is forced with -4.
      - no custom UA / headers are added, because the plain curl command worked.
      - output is written to a temp file, exactly like `curl -o ...`.
    """
    tmp_path = ROOT / ".nasdaqcom_curl_download.tmp"
    command = [
        "curl",
        "-4",
        "-L",
        "--http1.1",
        "--connect-timeout", "10",
        "--max-time", "60",
        url,
        "-o", str(tmp_path),
    ]

    try:
        completed = subprocess.run(command, capture_output=True, text=True, check=False, timeout=70)
    except FileNotFoundError as exc:
        raise DownloadError(f"{name}: curl is not installed") from exc
    except subprocess.TimeoutExpired as exc:
        raise DownloadError(f"{name}: curl subprocess timeout") from exc

    if completed.returncode != 0:
        stderr = (completed.stderr or "").strip()
        stdout = (completed.stdout or "").strip()
        detail = stderr or stdout or "no curl stderr/stdout"
        raise DownloadError(f"{name}: curl exit {completed.returncode}: {detail[:500]}")

    if not tmp_path.exists() or tmp_path.stat().st_size == 0:
        raise DownloadError(f"{name}: curl produced an empty file")

    body = tmp_path.read_bytes()
    try:
        tmp_path.unlink()
    except OSError:
        pass
    return body


def fetch_csv_bytes(url: str, name: str, referer: str | None) -> bytes:
    errors: list[str] = []

    # 1) Use the exact working path first: curl -4 -L --http1.1 ... -o file
    try:
        return fetch_with_curl(url, name, referer)
    except DownloadError as exc:
        errors.append(str(exc))

    # 2) Fallback only. Keep this short so startup doesn't hang on urllib.
    try:
        return fetch_with_urllib(url, name, referer)
    except DownloadError as exc:
        errors.append(f"urllib fallback: {exc}")

    raise DownloadError(" | ".join(errors))


def normalize_rows(rows: Iterable[tuple[str, float]], source_name: str) -> list[tuple[str, float]]:
    by_date: dict[str, float] = {}
    for date, close in rows:
        if is_date(date) and math.isfinite(float(close)) and float(close) > 0:
            by_date[date] = float(close)

    cleaned = sorted(by_date.items(), key=lambda item: item[0])
    if len(cleaned) < MIN_REQUIRED_ROWS:
        raise DownloadError(f"{source_name}: only {len(cleaned)} usable rows; need at least {MIN_REQUIRED_ROWS}")

    first, last = cleaned[0][0], cleaned[-1][0]
    if first > REQUIRED_START_ON_OR_BEFORE:
        raise DownloadError(f"{source_name}: starts at {first}; needs data by {REQUIRED_START_ON_OR_BEFORE}")
    if last < REQUIRED_END_ON_OR_AFTER:
        raise DownloadError(f"{source_name}: ends at {last}; needs data after {REQUIRED_END_ON_OR_AFTER}")
    return cleaned


def parse_csv_rows(body: bytes, source_name: str) -> list[tuple[str, float]]:
    text = decode_response(body).strip()
    if not text:
        raise DownloadError(f"{source_name}: empty response")
    if text.lstrip().startswith("<"):
        raise DownloadError(f"{source_name}: got HTML instead of CSV")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise DownloadError(f"{source_name}: response is not valid CSV")

    lower_to_real = {name.strip().lower(): name for name in reader.fieldnames if name}
    date_key = lower_to_real.get("observation_date") or lower_to_real.get("date") or lower_to_real.get("time")
    close_key = (
        lower_to_real.get(SERIES_ID.lower())
        or lower_to_real.get("close")
        or lower_to_real.get("adj close")
        or lower_to_real.get("adjclose")
    )
    if not date_key or not close_key:
        raise DownloadError(f"{source_name}: cannot identify date/close columns; columns={reader.fieldnames}")

    rows: list[tuple[str, float]] = []
    for row in reader:
        date = str(row.get(date_key, "")).strip().strip('"')
        close = to_float(row.get(close_key))
        if close is not None and is_date(date):
            rows.append((date, close))
    return normalize_rows(rows, source_name)


def rows_to_csv(rows: list[tuple[str, float]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["observation_date", SERIES_ID])
    for date, close in rows:
        writer.writerow([date, f"{close:.6f}".rstrip("0").rstrip(".")])
    return out.getvalue()


def load_cached_rows(reason: str) -> tuple[list[tuple[str, float]], dict[str, object]]:
    if not CSV_FILE.exists():
        raise DownloadError(reason)
    rows = parse_csv_rows(CSV_FILE.read_bytes(), "cached local startup CSV")
    meta = {
        "version": VERSION,
        "source": "cached local startup CSV",
        "source_url": str(CSV_FILE),
        "downloaded_at_utc": None,
        "rendered_at_utc": now_iso(),
        "first_date": rows[0][0],
        "last_date": rows[-1][0],
        "row_count": len(rows),
        "used_cache": True,
        "warning": reason,
    }
    return rows, meta


def download_rows_once_at_startup() -> tuple[list[tuple[str, float]], dict[str, object]]:
    print(f"Version: {VERSION}")
    print("Downloading Nasdaq Composite CSV once at server startup using curl first...")
    errors: list[str] = []

    for source in CSV_SOURCES:
        name = source["name"]
        url = source["url"]
        referer = source.get("referer")
        print(f"- Trying {name}")
        try:
            body = fetch_csv_bytes(url, name, referer)
            rows = parse_csv_rows(body, name)
            CSV_FILE.write_text(rows_to_csv(rows), encoding="utf-8")
            meta = {
                "version": VERSION,
                "source": name,
                "source_url": url,
                "downloaded_at_utc": now_iso(),
                "rendered_at_utc": now_iso(),
                "first_date": rows[0][0],
                "last_date": rows[-1][0],
                "row_count": len(rows),
                "used_cache": False,
                "warning": None,
            }
            META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"  OK: {len(rows):,} rows, {rows[0][0]} to {rows[-1][0]}")
            return rows, meta
        except DownloadError as exc:
            message = f"{name}: {exc}"
            print(f"  Failed: {message}")
            errors.append(message)

    reason = "All startup CSV downloads failed. " + " || ".join(errors)
    try:
        rows, meta = load_cached_rows(reason)
        META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Using cached CSV because live startup download failed.")
        return rows, meta
    except DownloadError:
        raise DownloadError(reason)


def find_on_or_after(rows: list[tuple[str, float]], date: str) -> int:
    lo, hi, ans = 0, len(rows) - 1, len(rows)
    while lo <= hi:
        mid = (lo + hi) >> 1
        if rows[mid][0] >= date:
            ans = mid
            hi = mid - 1
        else:
            lo = mid + 1
    if ans >= len(rows):
        raise RuntimeError(f"Cannot find trading day on or after {date}")
    return ans


def find_on_or_before(rows: list[tuple[str, float]], date: str) -> int:
    lo, hi, ans = 0, len(rows) - 1, -1
    while lo <= hi:
        mid = (lo + hi) >> 1
        if rows[mid][0] <= date:
            ans = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if ans < 0:
        raise RuntimeError(f"Cannot find trading day on or before {date}")
    return ans


def build_series(rows: list[tuple[str, float]], label: str, start_date: str, end_date: str | None) -> Series:
    start_idx = find_on_or_after(rows, start_date)
    end_idx = find_on_or_before(rows, end_date) if end_date else len(rows) - 1
    if end_idx <= start_idx:
        raise RuntimeError(f"Invalid date range for {label}")

    base_date, base_close = rows[start_idx]
    points: list[Point] = []
    for i in range(start_idx, end_idx + 1):
        date, close = rows[i]
        pct = (close / base_close - 1.0) * 100.0
        points.append(Point(x=i - start_idx, date=date, close=close, pct=pct))

    return Series(label=label, start_date=base_date, end_date=points[-1].date, base_close=base_close, points=points)


def nice_step(raw_step: float) -> float:
    if raw_step <= 0 or not math.isfinite(raw_step):
        return 1.0
    power = 10 ** math.floor(math.log10(raw_step))
    for m in (1, 2, 5, 10):
        if raw_step <= m * power:
            return m * power
    return 10 * power


def nice_ticks(min_val: float, max_val: float, target_count: int) -> list[float]:
    if min_val == max_val:
        return [min_val]
    step = nice_step((max_val - min_val) / max(1, target_count))
    start = math.floor(min_val / step) * step
    end = math.ceil(max_val / step) * step
    ticks: list[float] = []
    v = start
    # avoid infinite float loops
    for _ in range(200):
        if v > end + step * 0.5:
            break
        ticks.append(round(v, 10))
        v += step
    return ticks


def fmt_pct(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value:+.2f}%"


def fmt_num(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value:,.2f}"


def svg_path(points: list[Point], xscale, yscale) -> str:
    # Paths are more compact than polyline for thousands of points.
    if not points:
        return ""
    parts = [f"M {xscale(points[0].x):.2f} {yscale(points[0].pct):.2f}"]
    for p in points[1:]:
        parts.append(f"L {xscale(p.x):.2f} {yscale(p.pct):.2f}")
    return " ".join(parts)


def render_svg(net: Series, ai: Series) -> tuple[str, dict[str, object]]:
    width, height = 1280, 680
    margin_left, margin_right, margin_top, margin_bottom = 82, 38, 44, 76
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom

    latest_ai = ai.points[-1]
    net_by_x = {p.x: p for p in net.points}
    same_net = net_by_x.get(latest_ai.x)

    max_x = max(net.points[-1].x, ai.points[-1].x)
    all_pcts = [p.pct for p in net.points] + [p.pct for p in ai.points] + [0.0]
    min_y, max_y = min(all_pcts), max(all_pcts)
    pad = max(8.0, (max_y - min_y) * 0.08)
    min_y -= pad
    max_y += pad

    y_ticks = nice_ticks(min_y, max_y, 7)
    x_ticks = [t for t in nice_ticks(0, max_x, 9) if 0 <= t <= max_x]

    def xscale(x: float) -> float:
        return margin_left + (x / max(1, max_x)) * plot_w

    def yscale(y: float) -> float:
        return margin_top + (1 - ((y - min_y) / max(1e-9, max_y - min_y))) * plot_h

    blue = "#2f69c8"
    red = "#e23b3b"
    green = "#10a46f"
    yellow = "#f4b000"
    grid = "#d7dce8"
    text = "#1d2433"
    muted = "#667085"

    parts: list[str] = []
    parts.append(f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="Nasdaq Netscape versus ChatGPT chart">')
    parts.append('<rect x="0" y="0" width="100%" height="100%" fill="#ffffff" rx="16"/>')

    # title
    parts.append(f'<text x="{width/2:.0f}" y="26" text-anchor="middle" font-size="22" font-weight="800" fill="{text}">Nasdaq % Change After Release of Netscape vs. Release of ChatGPT</text>')

    # grid and axes
    for tick in y_ticks:
        y = yscale(tick)
        parts.append(f'<line x1="{margin_left}" y1="{y:.2f}" x2="{width-margin_right}" y2="{y:.2f}" stroke="{grid}" stroke-width="1"/>')
        parts.append(f'<text x="{margin_left-12}" y="{y+4:.2f}" text-anchor="end" font-size="13" fill="{muted}">{tick:.0f}%</text>')

    for tick in x_ticks:
        x = xscale(tick)
        parts.append(f'<line x1="{x:.2f}" y1="{margin_top}" x2="{x:.2f}" y2="{height-margin_bottom}" stroke="#eef1f6" stroke-width="1"/>')
        parts.append(f'<text x="{x:.2f}" y="{height-margin_bottom+26}" text-anchor="middle" font-size="13" fill="{muted}">{int(round(tick))}</text>')

    # zero line and axes
    if min_y <= 0 <= max_y:
        zy = yscale(0)
        parts.append(f'<line x1="{margin_left}" y1="{zy:.2f}" x2="{width-margin_right}" y2="{zy:.2f}" stroke="#8792a8" stroke-width="1.4"/>')
    parts.append(f'<line x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{height-margin_bottom}" stroke="#344054" stroke-width="1.2"/>')
    parts.append(f'<line x1="{margin_left}" y1="{height-margin_bottom}" x2="{width-margin_right}" y2="{height-margin_bottom}" stroke="#344054" stroke-width="1.2"/>')

    # current AI vertical marker
    marker_x = xscale(latest_ai.x)
    parts.append(f'<line x1="{marker_x:.2f}" y1="{margin_top}" x2="{marker_x:.2f}" y2="{height-margin_bottom}" stroke="{yellow}" stroke-width="2" stroke-dasharray="8 8"/>')

    # series lines
    parts.append(f'<path d="{svg_path(net.points, xscale, yscale)}" fill="none" stroke="{blue}" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/>')
    parts.append(f'<path d="{svg_path(ai.points, xscale, yscale)}" fill="none" stroke="{red}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')

    # latest dots
    def dot(p: Point, color: str, label: str) -> None:
        x, y = xscale(p.x), yscale(p.pct)
        parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5.5" fill="{color}" stroke="#ffffff" stroke-width="2"><title>{e(label)}: {e(p.date)} {fmt_pct(p.pct)}</title></circle>')

    if same_net:
        dot(same_net, blue, "Netscape same trading day")
    dot(latest_ai, red, "ChatGPT latest")

    # legend
    legend_y = margin_top + 28
    parts.append(f'<line x1="{margin_left+18}" y1="{legend_y}" x2="{margin_left+58}" y2="{legend_y}" stroke="{blue}" stroke-width="3"/>')
    parts.append(f'<text x="{margin_left+66}" y="{legend_y+5}" font-size="15" fill="{text}">Netscape, {e(net.start_date)}: {fmt_pct(same_net.pct) if same_net else "—"} through day {latest_ai.x}</text>')
    parts.append(f'<line x1="{margin_left+18}" y1="{legend_y+28}" x2="{margin_left+58}" y2="{legend_y+28}" stroke="{red}" stroke-width="4"/>')
    parts.append(f'<text x="{margin_left+66}" y="{legend_y+33}" font-size="15" fill="{text}">ChatGPT, {e(ai.start_date)}: {fmt_pct(latest_ai.pct)} through day {latest_ai.x}</text>')

    # axis titles
    parts.append(f'<text x="{width/2:.0f}" y="{height-20}" text-anchor="middle" font-size="15" fill="{muted}">發布後第 N 個交易日</text>')
    parts.append(f'<text x="22" y="{height/2:.0f}" transform="rotate(-90 22 {height/2:.0f})" text-anchor="middle" font-size="15" fill="{muted}">Nasdaq Composite 累計漲跌幅</text>')

    # annotation
    ann_x = min(width - margin_right - 210, marker_x + 14)
    ann_y = margin_top + 18
    parts.append(f'<rect x="{ann_x:.2f}" y="{ann_y:.2f}" width="200" height="58" rx="10" fill="#fff7dc" stroke="#f4b000"/>')
    parts.append(f'<text x="{ann_x+12:.2f}" y="{ann_y+23:.2f}" font-size="13" font-weight="700" fill="#7a5300">目前 AI 週期</text>')
    parts.append(f'<text x="{ann_x+12:.2f}" y="{ann_y+43:.2f}" font-size="13" fill="#7a5300">第 {latest_ai.x:,} 個交易日</text>')

    parts.append('</svg>')

    info = {
        "latest_ai": latest_ai,
        "same_net": same_net,
        "gap": (latest_ai.pct - same_net.pct) if same_net else None,
        "max_x": max_x,
        "min_y": min_y,
        "max_y": max_y,
    }
    return "\n".join(parts), info


def render_html(rows: list[tuple[str, float]], meta: dict[str, object]) -> str:
    net = build_series(rows, "Netscape", NETSCAPE_START, NETSCAPE_DISPLAY_END)
    ai = build_series(rows, "ChatGPT", CHATGPT_START, None)
    svg, info = render_svg(net, ai)

    latest_ai: Point = info["latest_ai"]  # type: ignore[assignment]
    same_net: Point | None = info["same_net"]  # type: ignore[assignment]
    gap: float | None = info["gap"]  # type: ignore[assignment]

    latest_date, latest_close = rows[-1]
    warning = meta.get("warning")
    warning_html = f'<div class="warn"><b>警告：</b>{e(warning)}</div>' if warning else ""
    cache_text = "使用本機快取資料。" if meta.get("used_cache") else "本次啟動時下載 CSV 後渲染。"

    rows_tail = rows[-5:]
    tail_trs = "\n".join(
        f"<tr><td>{e(d)}</td><td>{fmt_num(c)}</td></tr>" for d, c in rows_tail
    )

    net_pct = fmt_pct(same_net.pct) if same_net else "—"
    gap_pct = fmt_pct(gap) if gap is not None else "—"
    net_date = same_net.date if same_net else "—"

    return f'''<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Nasdaq Netscape vs ChatGPT - startup rendered v2</title>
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
    .chart {{ padding:14px; overflow:hidden; }}
    .note {{ padding:15px 17px; margin-top:16px; line-height:1.7; color:#344054; }}
    code {{ background:#f2f4f7; padding:2px 5px; border-radius:6px; }}
    a {{ color:#175cd3; }}
    .warn {{ color:#8a6100; background:#fff7dc; border:1px solid #f4c145; border-radius:12px; padding:10px 12px; margin-bottom:12px; }}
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

    <section class="grid">
      <div class="card"><div class="label">ChatGPT / AI 週期目前漲幅</div><div class="value" style="color:var(--red)">{fmt_pct(latest_ai.pct)}</div><div class="small">{e(ai.start_date)} → {e(latest_ai.date)}，第 {latest_ai.x:,} 個交易日；起點 Nasdaq {fmt_num(ai.base_close)}</div></div>
      <div class="card"><div class="label">Netscape 同交易日漲幅</div><div class="value" style="color:var(--blue)">{net_pct}</div><div class="small">{e(net.start_date)} → {e(net_date)}，同樣第 {latest_ai.x:,} 個交易日；起點 Nasdaq {fmt_num(net.base_close)}</div></div>
      <div class="card"><div class="label">AI 週期 vs Netscape 差距</div><div class="value" style="color:var(--green)">{gap_pct}</div><div class="small">AI 目前 {'高於' if gap is not None and gap >= 0 else '低於' if gap is not None else '—'} Netscape 同期。</div></div>
      <div class="card"><div class="label">CSV 最新日期</div><div class="value">{e(latest_date)}</div><div class="small">最新 Nasdaq close：{fmt_num(latest_close)}</div></div>
    </section>

    <section class="chart">
      {svg}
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
      {warning_html}
      <b>資料狀態：</b>{e(cache_text)} 資料來源：<code>{e(meta.get('source'))}</code>；下載時間 UTC：<code>{e(meta.get('downloaded_at_utc') or 'N/A')}</code>；資料範圍：<code>{e(meta.get('first_date'))}</code> → <code>{e(meta.get('last_date'))}</code>；筆數：<code>{int(meta.get('row_count') or len(rows)):,}</code>。
      <details>
        <summary>最新 5 筆 CSV 資料</summary>
        <table><thead><tr><th>date</th><th>NASDAQCOM close</th></tr></thead><tbody>{tail_trs}</tbody></table>
      </details>
    </section>
  </div>
</body>
</html>'''


class StaticHandler(BaseHTTPRequestHandler):
    allowed_files = {
        f"/{HTML_FILE.name}": HTML_FILE,
        f"/{CSV_FILE.name}": CSV_FILE,
        f"/{META_FILE.name}": META_FILE,
    }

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
        if path in {"/", "/index.html"}:
            self.send_response(302)
            self.send_header("Location", f"/{HTML_FILE.name}")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return

        if path == "/favicon.ico" or path.startswith("/.well-known/"):
            self.send_no_content()
            return

        file_path = self.allowed_files.get(path)
        if not file_path or not file_path.exists():
            body = f"Not found: {path}\n"
            data = body.encode("utf-8")
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return

        content = file_path.read_bytes()
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if file_path.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif file_path.suffix == ".csv":
            content_type = "text/csv; charset=utf-8"
        elif file_path.suffix == ".json":
            content_type = "application/json; charset=utf-8"

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)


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
    try:
        rows, meta = download_rows_once_at_startup()
        page = render_html(rows, meta)
        HTML_FILE.write_text(page, encoding="utf-8")
        # Ensure meta includes final output file after render.
        meta["rendered_html"] = str(HTML_FILE)
        meta["csv_file"] = str(CSV_FILE)
        META_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        print("\nCould not start server.", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        sys.exit(1)

    server = ThreadingHTTPServer(("127.0.0.1", port), StaticHandler)
    print("\nNasdaq startup-render server is running.")
    print(f"Version:       {VERSION}")
    print(f"Folder:        {ROOT}")
    print(f"CSV saved:     {CSV_FILE}")
    print(f"HTML rendered: {HTML_FILE}")
    print(f"Data:          {meta.get('source')} | {meta.get('first_date')} to {meta.get('last_date')} | {meta.get('row_count'):,} rows")
    print(f"Open:          http://127.0.0.1:{port}/")
    print("Update data:   Ctrl+C, then run this script again")
    print("Stop:          Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
