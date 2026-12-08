#!/usr/bin/env python3
"""Fetch BTC-USD daily candles from Yahoo Finance and generate weekly recap SVGs + stats JSON."""

from __future__ import annotations

import argparse
import datetime
import json
import sys
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape


REPO_ROOT = Path(__file__).resolve().parent.parent
CHARTS_DIR = REPO_ROOT / "public" / "charts"
YAHOO_URL_TEMPLATE = (
    "https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD"
    "?period1={period1}&period2={period2}&interval=1d"
)


def fetch_daily_candles(start_utc: datetime.date, end_ts: int) -> list[dict]:
    period1 = int(
        datetime.datetime(
            start_utc.year, start_utc.month, start_utc.day, tzinfo=datetime.timezone.utc
        ).timestamp()
    )
    url = YAHOO_URL_TEMPLATE.format(period1=period1, period2=end_ts)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))

    result = payload["chart"]["result"][0]
    timestamps = result.get("timestamp") or []
    quote = result["indicators"]["quote"][0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []

    by_date: dict[datetime.date, dict] = {}
    for ts, o, h, l, c in zip(timestamps, opens, highs, lows, closes):
        if None in (o, h, l, c):
            continue
        dt = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date()
        by_date[dt] = {
            "date": dt,
            "open": float(o),
            "high": float(h),
            "low": float(l),
            "close": float(c),
        }

    return [by_date[d] for d in sorted(by_date)]


def fmt_usd(value: float) -> str:
    return f"${round(value):,}"


def fmt_pct(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.1f}%"


def build_svg(
    window_candles: list[dict],
    week_start: datetime.date,
    week_end: datetime.date,
    week_stats: dict,
) -> str:
    width = 1200
    height = 750
    bg = "#0b0e11"
    up_color = "#10b981"
    down_color = "#f43f5e"
    accent = "#f59e0b"
    font = "system-ui, -apple-system, sans-serif"

    plot_x = 64.0
    plot_y = 148.0
    plot_w = 968.0
    plot_h = 496.0
    plot_right = plot_x + plot_w
    plot_bottom = plot_y + plot_h

    raw_high = max(c["high"] for c in window_candles)
    raw_low = min(c["low"] for c in window_candles)
    span = max(raw_high - raw_low, 1.0)
    pad = span * 0.10
    y_max = raw_high + pad
    y_min = max(0.0, raw_low - pad)
    y_span = max(y_max - y_min, 1.0)

    def y_of(price: float) -> float:
        return plot_y + (y_max - price) / y_span * plot_h

    n = len(window_candles)
    slot_w = plot_w / max(n, 1)
    body_w = min(20.0, max(6.0, slot_w * 0.56))

    # Locate target week indices inside window_candles
    target_indices = [
        i
        for i, c in enumerate(window_candles)
        if week_start <= c["date"] <= week_end
    ]

    change_pct = week_stats.get("rawChangePct", week_stats["changePct"])
    change_color = up_color if change_pct >= 0 else down_color
    date_header = (
        f"BTC/USD · {week_start.strftime('%Y/%m/%d')} – {week_end.strftime('%m/%d')}"
        if week_start.year == week_end.year
        else f"BTC/USD · {week_start.strftime('%Y/%m/%d')} – {week_end.strftime('%Y/%m/%d')}"
    )
    ohlc_line = (
        f"Open {fmt_usd(week_stats['open'])} · "
        f"High {fmt_usd(week_stats['high'])} · "
        f"Low {fmt_usd(week_stats['low'])} · "
        f"Close {fmt_usd(week_stats['close'])}"
    )

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        f'  <rect x="0" y="0" width="{width}" height="{height}" fill="{bg}" />',
        # Header
        f'  <text x="64" y="58" fill="#f4f4f5" font-family="{font}" font-size="30" font-weight="700">{escape(date_header)}</text>',
        f'  <text x="64" y="92" fill="#a1a1aa" font-family="{font}" font-size="16" font-weight="500">{escape(ohlc_line)}</text>',
        f'  <text x="1136" y="60" fill="{change_color}" font-family="{font}" font-size="32" font-weight="700" text-anchor="end">{escape(fmt_pct(change_pct))}</text>',
        f'  <text x="1136" y="90" fill="#71717a" font-family="{font}" font-size="13" font-weight="600" text-anchor="end">WEEKLY RETURN</text>',
        f'  <line x1="64" y1="116" x2="1136" y2="116" stroke="#1e242c" stroke-width="1" />',
    ]

    # Target week highlight shading
    if target_indices:
        first_idx = target_indices[0]
        last_idx = target_indices[-1]
        shade_x = plot_x + first_idx * slot_w
        shade_w = (last_idx - first_idx + 1) * slot_w
        lines.append(
            f'  <rect x="{shade_x:.1f}" y="{plot_y:.1f}" width="{shade_w:.1f}" height="{plot_h:.1f}" '
            f'fill="{accent}" fill-opacity="0.09" rx="6" />'
        )
        lines.append(
            f'  <line x1="{shade_x:.1f}" y1="{plot_y:.1f}" x2="{shade_x:.1f}" y2="{plot_bottom:.1f}" '
            f'stroke="{accent}" stroke-opacity="0.45" stroke-width="1.5" stroke-dasharray="4 4" />'
        )
        lines.append(
            f'  <text x="{shade_x + shade_w / 2:.1f}" y="{plot_y - 10:.1f}" fill="{accent}" '
            f'font-family="{font}" font-size="12" font-weight="600" text-anchor="middle">TARGET WEEK</text>'
        )

    # 5 horizontal price gridlines + right labels
    grid_steps = 5
    for idx in range(grid_steps):
        frac = idx / (grid_steps - 1)
        price_val = y_max - frac * y_span
        gy = plot_y + frac * plot_h
        lines.append(
            f'  <line x1="{plot_x:.1f}" y1="{gy:.1f}" x2="{plot_right:.1f}" y2="{gy:.1f}" '
            f'stroke="#1c222b" stroke-width="1" />'
        )
        lines.append(
            f'  <text x="{plot_right + 16:.1f}" y="{gy + 5:.1f}" fill="#a1a1aa" '
            f'font-family="{font}" font-size="14" font-weight="500">{escape(fmt_usd(price_val))}</text>'
        )

    # Subtle vertical week boundaries for prior weeks (Mondays)
    for i, c in enumerate(window_candles):
        if c["date"].weekday() == 0 and i > 0 and c["date"] != week_start:
            vx = plot_x + i * slot_w
            lines.append(
                f'  <line x1="{vx:.1f}" y1="{plot_y:.1f}" x2="{vx:.1f}" y2="{plot_bottom:.1f}" '
                f'stroke="#181d25" stroke-width="1" stroke-dasharray="3 4" />'
            )

    # Candlesticks
    for i, c in enumerate(window_candles):
        cx = plot_x + (i + 0.5) * slot_w
        is_up = c["close"] >= c["open"]
        color = up_color if is_up else down_color
        in_target = week_start <= c["date"] <= week_end
        opacity = "1" if in_target else "0.72"

        y_high = y_of(c["high"])
        y_low = y_of(c["low"])
        y_open = y_of(c["open"])
        y_close = y_of(c["close"])
        body_top = min(y_open, y_close)
        body_h = max(abs(y_close - y_open), 2.0)

        lines.append(
            f'  <line x1="{cx:.1f}" y1="{y_high:.1f}" x2="{cx:.1f}" y2="{y_low:.1f}" '
            f'stroke="{color}" stroke-width="2.2" stroke-opacity="{opacity}" />'
        )
        lines.append(
            f'  <rect x="{cx - body_w / 2:.1f}" y="{body_top:.1f}" width="{body_w:.1f}" height="{body_h:.1f}" '
            f'fill="{color}" fill-opacity="{opacity}" rx="2" />'
        )

    # X-axis labels (each Monday + last day)
    label_indices: list[int] = [
        i for i, c in enumerate(window_candles) if c["date"].weekday() == 0
    ]
    if n > 0 and (n - 1) not in label_indices:
        label_indices.append(n - 1)

    for i in label_indices:
        c = window_candles[i]
        cx = plot_x + (i + 0.5) * slot_w
        is_target_edge = week_start <= c["date"] <= week_end
        label_color = accent if is_target_edge else "#71717a"
        label_weight = "600" if is_target_edge else "500"
        lines.append(
            f'  <text x="{cx:.1f}" y="{plot_bottom + 28:.1f}" fill="{label_color}" '
            f'font-family="{font}" font-size="13" font-weight="{label_weight}" text-anchor="middle">'
            f'{c["date"].strftime("%m/%d")}</text>'
        )

    # Footer
    lines.append(
        f'  <line x1="64" y1="696" x2="1136" y2="696" stroke="#1e242c" stroke-width="1" />'
    )
    lines.append(
        f'  <text x="64" y="724" fill="#52525b" font-family="{font}" font-size="13">28-Day Daily Candles (UTC)</text>'
    )
    lines.append(
        f'  <text x="1136" y="724" fill="#71717a" font-family="{font}" font-size="13" text-anchor="end">'
        f'Data: Yahoo Finance · btc-journal.com</text>'
    )
    lines.append("</svg>\n")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate weekly BTC-USD candlestick SVGs and stats JSON."
    )
    parser.add_argument(
        "--start-date",
        default="2026-07-06",
        help="First recap Monday (YYYY-MM-DD, default: 2026-07-06)",
    )
    parser.add_argument(
        "--stats-out",
        default=None,
        help="Optional output path for weekly stats JSON (defaults to stdout).",
    )
    args = parser.parse_args()

    first_monday = datetime.date.fromisoformat(args.start_date)
    if first_monday.weekday() != 0:
        raise SystemExit(f"--start-date must be a Monday, got {first_monday} ({first_monday.strftime('%A')})")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_utc = now_utc.date()
    fetch_start = min(datetime.date(2026, 6, 1), first_monday - datetime.timedelta(days=35))

    candles = fetch_daily_candles(fetch_start, int(now_utc.timestamp()))
    if not candles:
        raise SystemExit("No candles returned from Yahoo Finance.")

    by_date = {c["date"]: c for c in candles}

    # Group into Mon-Sun weeks
    weeks_map: dict[datetime.date, list[dict]] = {}
    for c in candles:
        mon = c["date"] - datetime.timedelta(days=c["date"].weekday())
        weeks_map.setdefault(mon, []).append(c)

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    # Iterate every complete Monday from first_monday up to last complete Sunday (< today_utc)
    results: list[dict] = []
    mon = first_monday
    while True:
        sun = mon + datetime.timedelta(days=6)
        if sun >= today_utc:
            break

        week_candles = sorted(weeks_map.get(mon, []), key=lambda x: x["date"])
        if not week_candles:
            raise SystemExit(f"Missing all candles for week starting {mon}")

        w_open = week_candles[0]["open"]
        w_close = week_candles[-1]["close"]
        w_high = max(c["high"] for c in week_candles)
        w_low = min(c["low"] for c in week_candles)
        change_pct = (w_close - w_open) / w_open * 100.0
        range_pct = (w_high - w_low) / w_low * 100.0

        # Prior week stats
        prior_mon = mon - datetime.timedelta(days=7)
        prior_candles = sorted(weeks_map.get(prior_mon, []), key=lambda x: x["date"])
        prior_stats = None
        position_vs_prior = "unknown"
        if prior_candles:
            p_open = prior_candles[0]["open"]
            p_close = prior_candles[-1]["close"]
            p_high = max(c["high"] for c in prior_candles)
            p_low = min(c["low"] for c in prior_candles)
            prior_stats = {
                "startDate": prior_mon.isoformat(),
                "endDate": (prior_mon + datetime.timedelta(days=6)).isoformat(),
                "open": round(p_open, 2),
                "high": round(p_high, 2),
                "low": round(p_low, 2),
                "close": round(p_close, 2),
            }
            if w_close > p_high:
                position_vs_prior = "above_prior_high"
            elif w_close < p_low:
                position_vs_prior = "below_prior_low"
            else:
                position_vs_prior = "inside_prior_range"

        # Daily close-to-close % changes within the week
        daily_moves: list[dict] = []
        for c in week_candles:
            prev_date = c["date"] - datetime.timedelta(days=1)
            prev_candle = by_date.get(prev_date)
            prev_close = prev_candle["close"] if prev_candle else c["open"]
            pct = (c["close"] - prev_close) / prev_close * 100.0
            daily_moves.append(
                {
                    "date": c["date"].isoformat(),
                    "pct": round(pct, 2),
                    "close": round(c["close"], 2),
                }
            )

        biggest_up = max(daily_moves, key=lambda x: x["pct"])
        biggest_down = min(daily_moves, key=lambda x: x["pct"])

        week_entry = {
            "startDate": mon.isoformat(),
            "endDate": sun.isoformat(),
            "daysCount": len(week_candles),
            "open": round(w_open, 2),
            "high": round(w_high, 2),
            "low": round(w_low, 2),
            "close": round(w_close, 2),
            "changePct": round(change_pct, 2),
            "rangePct": round(range_pct, 2),
            "priorWeek": prior_stats,
            "positionVsPrior": position_vs_prior,
            "biggestUpDay": biggest_up,
            "biggestDownDay": biggest_down,
            "chart": f"/charts/weekly-{mon.isoformat()}.svg",
        }
        results.append(week_entry)

        # Build 28-day window ending on Sunday
        window_start = sun - datetime.timedelta(days=27)
        window_candles = [
            c for c in candles if window_start <= c["date"] <= sun
        ]
        svg_stats = {**week_entry, "rawChangePct": change_pct}
        svg_text = build_svg(window_candles, mon, sun, svg_stats)
        svg_path = CHARTS_DIR / f"weekly-{mon.isoformat()}.svg"
        svg_path.write_text(svg_text, encoding="utf-8")

        mon += datetime.timedelta(days=7)

    output_json = json.dumps(results, ensure_ascii=False, indent=2)
    if args.stats_out:
        out_path = Path(args.stats_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_json + "\n", encoding="utf-8")
        print(
            f"Generated {len(results)} SVG charts in {CHARTS_DIR} and wrote stats to {out_path}",
            file=sys.stderr,
        )
    else:
        print(output_json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
