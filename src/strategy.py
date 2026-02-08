"""Trading strategy: translate nightly analysis into Alpaca paper orders.

This module defines a rules-based strategy for generating paper trades:

ENTRY RULES (next-day market orders):
  1. Trend-aligned + strong ADX (>=25): bracket order in trend direction.
     - TP = 1.5x ATR, SL = 1x ATR  (swing)
     - If ADX >= 30 and all timeframes aligned: widen TP to 2.5x ATR for
       continuation trades.
  2. Mean-reversion: RSI <= 30 near support → buy; RSI >= 70 near resistance → sell.
     - TP = nearest S/R level, SL = 1x ATR beyond entry.

POSITION MANAGEMENT:
  - Trail stops on continuation trades (update nightly).
  - Close if trend alignment breaks or ADX drops below 20.

All trades go through Alpaca paper — no real money.
"""

from dataclasses import dataclass, field
from typing import Optional

from src.alpaca_trader import (
    close_position,
    compute_shares,
    get_account_snapshot,
    list_open_positions,
    submit_bracket_order,
)
from src.config import MIN_DOLLAR_MOVE
from src.data_fetcher import fetch_price_history, get_closing_price
from src.technical_analysis import (
    SupportResistance,
    TrendInfo,
    compute_support_resistance,
    compute_trend,
)


@dataclass
class TradeIdea:
    symbol: str
    side: str              # "buy" or "sell"
    entry_price: float
    take_profit: float
    stop_loss: float
    shares: int
    rationale: str
    trade_type: str        # "continuation", "swing", "mean_reversion"


def _nearest_above(price: float, levels: list[float]) -> Optional[float]:
    above = [lv for lv in levels if lv > price]
    return min(above) if above else None


def _nearest_below(price: float, levels: list[float]) -> Optional[float]:
    below = [lv for lv in levels if lv < price]
    return max(below) if below else None


def generate_trade_ideas(
    symbols: list[str],
    dry_run: bool = True,
) -> list[TradeIdea]:
    """Scan watchlist and return actionable trade ideas.

    If dry_run=False, also submits bracket orders to Alpaca paper.
    """
    ideas: list[TradeIdea] = []

    try:
        account = get_account_snapshot()
        equity = account.equity
    except Exception:
        print("  [WARN] Could not connect to Alpaca. Generating ideas without live sizing.")
        equity = 100_000.0  # fallback for idea generation

    open_syms = set()
    try:
        for pos in list_open_positions():
            open_syms.add(pos.get("symbol", ""))
    except Exception:
        pass

    for symbol in symbols:
        df = fetch_price_history(symbol, days=120)
        if df is None or len(df) < 50:
            continue

        price = get_closing_price(df)
        trend = compute_trend(df)
        sr = compute_support_resistance(df)
        atr = trend.atr

        if atr <= 0 or price <= 0:
            continue

        idea = _evaluate_symbol(symbol, price, trend, sr, atr, equity)
        if idea is not None:
            ideas.append(idea)

            # Submit to Alpaca paper if not dry run and not already holding
            if not dry_run and symbol not in open_syms:
                submit_bracket_order(
                    symbol=idea.symbol,
                    side=idea.side,
                    qty=idea.shares,
                    take_profit=idea.take_profit,
                    stop_loss=idea.stop_loss,
                )

    return ideas


def _evaluate_symbol(
    symbol: str,
    price: float,
    trend: TrendInfo,
    sr: SupportResistance,
    atr: float,
    equity: float,
) -> Optional[TradeIdea]:
    """Decide whether to generate a trade idea for this symbol."""

    # --- Strategy 1: Trend continuation (strong aligned trend) ---
    if trend.trend_alignment == "aligned_bull" and trend.adx >= 25:
        multiplier = 2.5 if trend.adx >= 30 else 1.5
        tp = price + (atr * multiplier)
        sl = price - atr
        shares = compute_shares(price, equity, atr)
        trade_type = "continuation" if trend.adx >= 30 else "swing"
        return TradeIdea(
            symbol=symbol, side="buy",
            entry_price=price, take_profit=round(tp, 2), stop_loss=round(sl, 2),
            shares=shares,
            rationale=(
                f"Bullish alignment (ADX={trend.adx}). "
                f"TP={multiplier}x ATR at ${tp:.2f}, SL at ${sl:.2f}."
            ),
            trade_type=trade_type,
        )

    if trend.trend_alignment == "aligned_bear" and trend.adx >= 25:
        multiplier = 2.5 if trend.adx >= 30 else 1.5
        tp = price - (atr * multiplier)
        sl = price + atr
        shares = compute_shares(price, equity, atr)
        trade_type = "continuation" if trend.adx >= 30 else "swing"
        return TradeIdea(
            symbol=symbol, side="sell",
            entry_price=price, take_profit=round(tp, 2), stop_loss=round(sl, 2),
            shares=shares,
            rationale=(
                f"Bearish alignment (ADX={trend.adx}). "
                f"TP={multiplier}x ATR at ${tp:.2f}, SL at ${sl:.2f}."
            ),
            trade_type=trade_type,
        )

    # --- Strategy 2: Mean-reversion near extremes ---
    if trend.rsi <= 30 and sr.supports:
        nearest_sup = _nearest_below(price, sr.supports)
        if nearest_sup and abs(price - nearest_sup) / price < 0.02:
            # Price is within 2% of support and RSI oversold
            tp_level = _nearest_above(price, sr.resistances)
            tp = tp_level if tp_level else price + (atr * 1.5)
            sl = nearest_sup - atr
            shares = compute_shares(price, equity, atr)
            return TradeIdea(
                symbol=symbol, side="buy",
                entry_price=price, take_profit=round(tp, 2), stop_loss=round(sl, 2),
                shares=shares,
                rationale=(
                    f"Mean-reversion BUY: RSI={trend.rsi}, near support ${nearest_sup:.2f}. "
                    f"TP=${tp:.2f}, SL=${sl:.2f}."
                ),
                trade_type="mean_reversion",
            )

    if trend.rsi >= 70 and sr.resistances:
        nearest_res = _nearest_above(price, sr.resistances)
        if nearest_res and abs(nearest_res - price) / price < 0.02:
            tp_level = _nearest_below(price, sr.supports)
            tp = tp_level if tp_level else price - (atr * 1.5)
            sl = nearest_res + atr
            shares = compute_shares(price, equity, atr)
            return TradeIdea(
                symbol=symbol, side="sell",
                entry_price=price, take_profit=round(tp, 2), stop_loss=round(sl, 2),
                shares=shares,
                rationale=(
                    f"Mean-reversion SHORT: RSI={trend.rsi}, near resistance ${nearest_res:.2f}. "
                    f"TP=${tp:.2f}, SL=${sl:.2f}."
                ),
                trade_type="mean_reversion",
            )

    return None


def manage_open_positions(symbols: list[str]) -> list[str]:
    """Nightly check: close positions whose trend has broken down."""
    actions: list[str] = []
    try:
        positions = list_open_positions()
    except Exception:
        return ["Could not connect to Alpaca to manage positions."]

    for pos in positions:
        sym = pos.get("symbol", "")
        if sym not in symbols:
            continue

        side = "long" if float(pos.get("qty", 0)) > 0 else "short"
        df = fetch_price_history(sym, days=60)
        if df is None:
            continue

        trend = compute_trend(df)

        # Close if alignment breaks or ADX collapses
        should_close = False
        reason = ""
        if side == "long" and trend.trend_alignment != "aligned_bull":
            should_close = True
            reason = f"Trend alignment broke (was long, now {trend.trend_alignment})"
        elif side == "short" and trend.trend_alignment != "aligned_bear":
            should_close = True
            reason = f"Trend alignment broke (was short, now {trend.trend_alignment})"
        elif trend.adx < 20:
            should_close = True
            reason = f"ADX collapsed to {trend.adx}"

        if should_close:
            closed = close_position(sym)
            status = "CLOSED" if closed else "FAILED TO CLOSE"
            actions.append(f"  {sym}: {status} — {reason}")

    return actions
