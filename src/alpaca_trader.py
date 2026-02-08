"""Alpaca Markets paper-trading integration.

Provides helpers to:
- Check account status and buying power
- Submit bracket orders (entry + stop-loss + take-profit)
- List and manage open positions
- Close positions

All calls go to the PAPER endpoint — no real money at risk.
"""

from dataclasses import dataclass
from typing import Optional

import alpaca_trade_api as tradeapi

from src.config import (
    ALPACA_API_KEY,
    ALPACA_BASE_URL,
    ALPACA_SECRET_KEY,
    DEFAULT_POSITION_PCT,
    MAX_POSITIONS,
)


def _get_api() -> tradeapi.REST:
    """Return an authenticated Alpaca REST client (paper)."""
    if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
        raise RuntimeError(
            "ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in .env"
        )
    return tradeapi.REST(
        ALPACA_API_KEY,
        ALPACA_SECRET_KEY,
        ALPACA_BASE_URL,
        api_version="v2",
    )


# ---------------------------------------------------------------------------
# Account helpers
# ---------------------------------------------------------------------------

@dataclass
class AccountSnapshot:
    equity: float
    buying_power: float
    cash: float
    open_positions: int
    daily_pnl: float


def get_account_snapshot() -> AccountSnapshot:
    api = _get_api()
    acct = api.get_account()
    positions = api.list_positions()
    return AccountSnapshot(
        equity=float(acct.equity),
        buying_power=float(acct.buying_power),
        cash=float(acct.cash),
        open_positions=len(positions),
        daily_pnl=float(acct.equity) - float(acct.last_equity),
    )


# ---------------------------------------------------------------------------
# Position sizing
# ---------------------------------------------------------------------------

def compute_shares(
    price: float,
    equity: float,
    atr: float,
    position_pct: float = DEFAULT_POSITION_PCT,
) -> int:
    """Compute share count using a fixed-percent-of-equity model.

    Also caps risk per trade at 1x ATR per share so the stop loss
    doesn't exceed ~1% of equity.
    """
    if price <= 0 or equity <= 0:
        return 0
    dollar_alloc = equity * position_pct
    shares_by_alloc = int(dollar_alloc / price)

    # Risk cap: lose at most 1% of equity if stopped out at 1 ATR
    if atr > 0:
        max_risk = equity * 0.01
        shares_by_risk = int(max_risk / atr)
        return max(1, min(shares_by_alloc, shares_by_risk))

    return max(1, shares_by_alloc)


# ---------------------------------------------------------------------------
# Order submission
# ---------------------------------------------------------------------------

def submit_bracket_order(
    symbol: str,
    side: str,           # "buy" or "sell"
    qty: int,
    take_profit: float,
    stop_loss: float,
) -> Optional[dict]:
    """Submit a bracket (OTO) order: market entry + limit TP + stop SL.

    Returns the order dict from Alpaca on success, None on failure.
    """
    api = _get_api()

    # Guard: don't exceed max positions
    current_positions = len(api.list_positions())
    if current_positions >= MAX_POSITIONS:
        print(f"  [SKIP] Already at {MAX_POSITIONS} open positions.")
        return None

    try:
        order = api.submit_order(
            symbol=symbol,
            qty=qty,
            side=side,
            type="market",
            time_in_force="day",
            order_class="bracket",
            take_profit={"limit_price": round(take_profit, 2)},
            stop_loss={"stop_price": round(stop_loss, 2)},
        )
        print(f"  [ORDER] {side.upper()} {qty} {symbol} bracket submitted "
              f"(TP={take_profit:.2f}, SL={stop_loss:.2f})")
        return order._raw
    except Exception as exc:
        print(f"  [ERROR] submitting order for {symbol}: {exc}")
        return None


def submit_simple_order(
    symbol: str,
    side: str,
    qty: int,
    order_type: str = "market",
    limit_price: Optional[float] = None,
    time_in_force: str = "day",
) -> Optional[dict]:
    """Submit a simple (non-bracket) order."""
    api = _get_api()
    try:
        kwargs = {
            "symbol": symbol,
            "qty": qty,
            "side": side,
            "type": order_type,
            "time_in_force": time_in_force,
        }
        if order_type == "limit" and limit_price is not None:
            kwargs["limit_price"] = round(limit_price, 2)

        order = api.submit_order(**kwargs)
        print(f"  [ORDER] {side.upper()} {qty} {symbol} ({order_type})")
        return order._raw
    except Exception as exc:
        print(f"  [ERROR] submitting order for {symbol}: {exc}")
        return None


# ---------------------------------------------------------------------------
# Position management
# ---------------------------------------------------------------------------

def list_open_positions() -> list[dict]:
    """Return a list of open position dicts."""
    api = _get_api()
    return [p._raw for p in api.list_positions()]


def close_position(symbol: str) -> bool:
    """Close the entire position for a symbol. Returns True on success."""
    api = _get_api()
    try:
        api.close_position(symbol)
        print(f"  [CLOSE] Position in {symbol} closed.")
        return True
    except Exception as exc:
        print(f"  [ERROR] closing {symbol}: {exc}")
        return False


def get_open_orders() -> list[dict]:
    """Return a list of all open (pending) orders."""
    api = _get_api()
    return [o._raw for o in api.list_orders(status="open")]


def cancel_all_orders() -> None:
    """Cancel every open order."""
    api = _get_api()
    api.cancel_all_orders()
    print("  [CANCEL] All open orders cancelled.")
