"""Generate the nightly stock report and (optionally) submit paper trades."""

import datetime as dt
from typing import Optional

import numpy as np

from src.config import MIN_DOLLAR_MOVE, WATCHLIST
from src.data_fetcher import fetch_news_yfinance, fetch_price_history, get_closing_price
from src.technical_analysis import (
    TrendInfo,
    compute_support_resistance,
    compute_trend,
)


def _format_news(news_items: list[dict]) -> str:
    if not news_items:
        return "  (no recent news)"
    lines = []
    for item in news_items:
        pub = item.get("publisher", "")
        title = item.get("title", "")
        link = item.get("link", "")
        lines.append(f"  - [{pub}] {title}")
        if link:
            lines.append(f"    {link}")
    return "\n".join(lines)


def _format_levels(label: str, levels: list[float]) -> str:
    if not levels:
        return f"  {label}: --"
    return f"  {label}: " + ", ".join(f"${lv:,.2f}" for lv in levels)


def _trend_emoji(trend: str) -> str:
    """ASCII-safe directional indicator."""
    return {"bullish": "(UP)", "bearish": "(DN)", "neutral": "(--)"}.get(trend, "")


def build_symbol_report(symbol: str) -> str:
    """Build the full text block for a single symbol."""
    sections: list[str] = []

    # ---- Price data ----
    df = fetch_price_history(symbol)
    close = get_closing_price(df)
    close_str = f"${close:,.2f}" if not np.isnan(close) else "N/A"
    sections.append(f"{'='*60}")
    sections.append(f"  {symbol}  |  Close: {close_str}")
    sections.append(f"{'='*60}")

    # ---- News ----
    news = fetch_news_yfinance(symbol)
    sections.append("\n  NEWS:")
    sections.append(_format_news(news))

    # ---- Support / Resistance ----
    sr = compute_support_resistance(df)
    sections.append("\n  SUPPORT / RESISTANCE:")
    sections.append(_format_levels("Support ", sr.supports))
    sections.append(_format_levels("Resistance", sr.resistances))

    # ---- Trend analysis ----
    trend: TrendInfo = compute_trend(df)
    sections.append("\n  TREND ANALYSIS:")
    sections.append(
        f"  Short (10d): {trend.short_trend} {_trend_emoji(trend.short_trend)}  |  "
        f"Medium (20d): {trend.medium_trend} {_trend_emoji(trend.medium_trend)}  |  "
        f"Long (50d): {trend.long_trend} {_trend_emoji(trend.long_trend)}"
    )
    sections.append(f"  ADX: {trend.adx}  |  RSI: {trend.rsi}  |  ATR: ${trend.atr}")
    sections.append(f"  Alignment: {trend.trend_alignment}")

    # ---- Recommendation ----
    sections.append("\n  RECOMMENDATION:")
    # Wrap recommendation text at ~78 chars for readability
    rec_words = trend.recommendation.split(" | ")
    for part in rec_words:
        sections.append(f"  >> {part}")

    return "\n".join(sections)


def build_full_report(symbols: Optional[list[str]] = None) -> str:
    """Generate the complete nightly report for all watchlist symbols."""
    symbols = symbols or WATCHLIST
    timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    header = [
        "#" * 60,
        f"#  NIGHTLY STOCK REPORT  —  {timestamp}",
        f"#  Watchlist: {', '.join(symbols)}",
        "#" * 60,
        "",
    ]

    body = []
    for sym in symbols:
        print(f"Analyzing {sym} ...")
        body.append(build_symbol_report(sym))
        body.append("")  # blank line between symbols

    footer = [
        "",
        "-" * 60,
        "Report complete. Review recommendations above before placing",
        "any paper trades. Always verify with your own analysis.",
        "-" * 60,
    ]

    return "\n".join(header + body + footer)
