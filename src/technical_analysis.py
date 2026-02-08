"""Technical analysis: support/resistance, trend classification, and trade signals.

This module answers three questions for every symbol:
1. Where are the key support and resistance levels?
2. Is price in a trend (and how strong), or range-bound?
3. Should a retail swing trader treat this as a scalp, a swing, or a
   multi-day/week continuation trade?
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import ta  # technical analysis library


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class SupportResistance:
    """Key price levels."""
    supports: list[float] = field(default_factory=list)
    resistances: list[float] = field(default_factory=list)


@dataclass
class TrendInfo:
    short_trend: str = "neutral"    # "bullish" / "bearish" / "neutral"
    medium_trend: str = "neutral"
    long_trend: str = "neutral"
    adx: float = 0.0               # trend strength 0-100
    rsi: float = 50.0
    atr: float = 0.0               # average true range (dollar volatility)
    atr_pct: float = 0.0           # ATR as % of price
    trend_alignment: str = "mixed"  # "aligned_bull" / "aligned_bear" / "mixed"
    recommendation: str = ""        # human-readable advice


# ---------------------------------------------------------------------------
# Support / Resistance via pivot-point clustering
# ---------------------------------------------------------------------------

def _find_pivots(df: pd.DataFrame, window: int = 5) -> tuple[list[float], list[float]]:
    """Identify local highs and lows as pivot points."""
    highs = []
    lows = []
    h = df["High"].values
    l = df["Low"].values
    for i in range(window, len(df) - window):
        if h[i] == max(h[i - window: i + window + 1]):
            highs.append(float(h[i]))
        if l[i] == min(l[i - window: i + window + 1]):
            lows.append(float(l[i]))
    return highs, lows


def _cluster_levels(prices: list[float], tolerance_pct: float = 0.015) -> list[float]:
    """Merge nearby price levels into clusters (weighted average)."""
    if not prices:
        return []
    prices = sorted(prices)
    clusters: list[list[float]] = [[prices[0]]]
    for p in prices[1:]:
        if abs(p - clusters[-1][-1]) / clusters[-1][-1] <= tolerance_pct:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    # return mean of each cluster, sorted
    return sorted(round(np.mean(c), 2) for c in clusters)


def compute_support_resistance(df: pd.DataFrame) -> SupportResistance:
    """Return clustered support and resistance levels from daily data."""
    if df is None or len(df) < 20:
        return SupportResistance()
    pivot_highs, pivot_lows = _find_pivots(df, window=5)
    last_close = float(df["Close"].iloc[-1])

    supports = [lv for lv in _cluster_levels(pivot_lows) if lv < last_close]
    resistances = [lv for lv in _cluster_levels(pivot_highs) if lv > last_close]

    # Keep closest 4 on each side
    supports = sorted(supports, reverse=True)[:4]
    resistances = sorted(resistances)[:4]

    return SupportResistance(supports=supports, resistances=resistances)


# ---------------------------------------------------------------------------
# Trend analysis
# ---------------------------------------------------------------------------

def _ma_trend(series: pd.Series, period: int) -> str:
    """Compare latest close to a simple moving average."""
    if len(series) < period:
        return "neutral"
    ma = series.rolling(period).mean().iloc[-1]
    last = series.iloc[-1]
    if last > ma * 1.005:
        return "bullish"
    elif last < ma * 0.995:
        return "bearish"
    return "neutral"


def compute_trend(df: pd.DataFrame) -> TrendInfo:
    """Compute multi-timeframe trend metrics."""
    if df is None or len(df) < 50:
        return TrendInfo()

    close = df["Close"]
    high = df["High"]
    low = df["Low"]

    short_trend = _ma_trend(close, 10)
    medium_trend = _ma_trend(close, 20)
    long_trend = _ma_trend(close, 50)

    # ADX — trend strength
    adx_indicator = ta.trend.ADXIndicator(high, low, close, window=14)
    adx_val = adx_indicator.adx().iloc[-1]
    if np.isnan(adx_val):
        adx_val = 0.0

    # RSI
    rsi_indicator = ta.momentum.RSIIndicator(close, window=14)
    rsi_val = rsi_indicator.rsi().iloc[-1]
    if np.isnan(rsi_val):
        rsi_val = 50.0

    # ATR
    atr_indicator = ta.volatility.AverageTrueRange(high, low, close, window=14)
    atr_val = atr_indicator.average_true_range().iloc[-1]
    if np.isnan(atr_val):
        atr_val = 0.0
    last_price = float(close.iloc[-1])
    atr_pct = (atr_val / last_price * 100) if last_price else 0.0

    # Alignment
    trends = [short_trend, medium_trend, long_trend]
    if all(t == "bullish" for t in trends):
        alignment = "aligned_bull"
    elif all(t == "bearish" for t in trends):
        alignment = "aligned_bear"
    else:
        alignment = "mixed"

    # Build recommendation text
    recommendation = _build_recommendation(
        short_trend, medium_trend, long_trend,
        adx_val, rsi_val, atr_val, atr_pct,
        alignment, last_price,
    )

    return TrendInfo(
        short_trend=short_trend,
        medium_trend=medium_trend,
        long_trend=long_trend,
        adx=round(adx_val, 2),
        rsi=round(rsi_val, 2),
        atr=round(atr_val, 2),
        atr_pct=round(atr_pct, 2),
        trend_alignment=alignment,
        recommendation=recommendation,
    )


def _build_recommendation(
    short: str, medium: str, long_: str,
    adx: float, rsi: float, atr: float, atr_pct: float,
    alignment: str, price: float,
) -> str:
    """Generate a plain-English recommendation for the nightly report."""
    parts: list[str] = []

    # ---- Trend duration advice ----
    if alignment in ("aligned_bull", "aligned_bear"):
        direction = "LONG" if alignment == "aligned_bull" else "SHORT"
        if adx >= 30:
            parts.append(
                f"STRONG TREND {direction}: All timeframes aligned and ADX={adx:.0f} "
                f"confirms momentum. Favor multi-day continuation trades. "
                f"Trail stops using the 10-day MA or 1.5x ATR (${atr:.2f})."
            )
        elif adx >= 25:
            parts.append(
                f"MODERATE TREND {direction}: Timeframes aligned, ADX={adx:.0f}. "
                f"Suitable for swing holds of 2-5 days. "
                f"Tighten stops if ADX drops below 25."
            )
        else:
            parts.append(
                f"WEAK TREND {direction}: Aligned but ADX={adx:.0f} is low. "
                f"Prefer intraday swings with tight stops over holds."
            )
    else:
        parts.append(
            "MIXED/CHOPPY: Timeframes disagree — favor scalps and intraday "
            "swings only. Wait for alignment before adding size."
        )

    # ---- RSI extremes ----
    if rsi >= 70:
        parts.append(
            f"RSI={rsi:.0f} — overbought. If long, tighten stops or take "
            f"partial profits. Watch for mean-reversion short setups."
        )
    elif rsi <= 30:
        parts.append(
            f"RSI={rsi:.0f} — oversold. If short, consider covering. "
            f"Watch for reversal long entries near support."
        )

    # ---- Volatility / ATR context ----
    if atr_pct >= 3.0:
        parts.append(
            f"HIGH VOLATILITY (ATR {atr_pct:.1f}% of price). "
            f"Wide stops needed (~${atr:.2f}/day). Size down."
        )
    elif atr_pct >= 1.5:
        parts.append(
            f"MODERATE VOLATILITY (ATR {atr_pct:.1f}%). "
            f"Normal swing-trade stop widths apply."
        )
    else:
        parts.append(
            f"LOW VOLATILITY (ATR {atr_pct:.1f}%). "
            f"Consider tighter stops or skip — limited move potential."
        )

    # ---- Dollar-move feasibility ----
    # A $10 move requires price to move by $10/price * 100 %
    pct_for_10 = (10.0 / price * 100) if price else 0
    days_for_10 = (10.0 / atr) if atr else float("inf")
    if days_for_10 <= 3:
        parts.append(
            f"$10 MOVE: Achievable in ~{days_for_10:.1f} days at current ATR. "
            f"That is a {pct_for_10:.1f}% move."
        )
    elif days_for_10 <= 10:
        parts.append(
            f"$10 MOVE: Would take ~{days_for_10:.0f} days at current ATR "
            f"({pct_for_10:.1f}% move). Multi-day hold required."
        )
    else:
        parts.append(
            f"$10 MOVE: Unlikely near-term (~{days_for_10:.0f} days at current ATR, "
            f"{pct_for_10:.1f}% move). Focus on smaller targets or skip."
        )

    return " | ".join(parts)
