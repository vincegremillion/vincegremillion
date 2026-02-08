#!/usr/bin/env python3
"""Entry point for the Stock News Scheduler & Paper Trading System.

Usage:
    # Run the nightly report once (no scheduling, no orders)
    python main.py --once

    # Run the nightly report once AND submit paper trades
    python main.py --once --trade

    # Start the 8:30 PM CT daily scheduler (report only)
    python main.py

    # Start the scheduler AND auto-submit paper trades
    python main.py --trade

    # Show Alpaca account status
    python main.py --account

    # List current open positions
    python main.py --positions

    # Cancel all open orders
    python main.py --cancel-orders
"""

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Nightly stock report & Alpaca paper-trading system"
    )
    parser.add_argument(
        "--once", action="store_true",
        help="Run the report once and exit (no scheduler loop).",
    )
    parser.add_argument(
        "--trade", action="store_true",
        help="Enable auto paper-trading (submit bracket orders to Alpaca).",
    )
    parser.add_argument(
        "--account", action="store_true",
        help="Print Alpaca paper account summary and exit.",
    )
    parser.add_argument(
        "--positions", action="store_true",
        help="Print open Alpaca positions and exit.",
    )
    parser.add_argument(
        "--cancel-orders", action="store_true",
        help="Cancel all open Alpaca orders and exit.",
    )
    parser.add_argument(
        "--symbols", type=str, default="",
        help="Comma-separated list of symbols to override the default watchlist.",
    )

    args = parser.parse_args()

    # --account
    if args.account:
        from src.alpaca_trader import get_account_snapshot
        snap = get_account_snapshot()
        print(f"Equity:         ${snap.equity:,.2f}")
        print(f"Buying Power:   ${snap.buying_power:,.2f}")
        print(f"Cash:           ${snap.cash:,.2f}")
        print(f"Open Positions: {snap.open_positions}")
        print(f"Daily P&L:      ${snap.daily_pnl:+,.2f}")
        return

    # --positions
    if args.positions:
        from src.alpaca_trader import list_open_positions
        positions = list_open_positions()
        if not positions:
            print("No open positions.")
            return
        for p in positions:
            sym = p.get("symbol", "?")
            qty = p.get("qty", 0)
            avg = p.get("avg_entry_price", 0)
            pnl = p.get("unrealized_pl", 0)
            print(f"  {sym}: {qty} shares @ ${float(avg):,.2f}  P&L: ${float(pnl):+,.2f}")
        return

    # --cancel-orders
    if args.cancel_orders:
        from src.alpaca_trader import cancel_all_orders
        cancel_all_orders()
        return

    # Override watchlist if --symbols provided
    if args.symbols:
        import src.config as cfg
        cfg.WATCHLIST = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
        print(f"Watchlist overridden: {cfg.WATCHLIST}")

    # --once
    if args.once:
        from src.scheduler import nightly_job
        nightly_job(auto_trade=args.trade)
        return

    # Default: start the daily scheduler
    from src.scheduler import run_scheduler
    run_scheduler(auto_trade=args.trade)


if __name__ == "__main__":
    main()
