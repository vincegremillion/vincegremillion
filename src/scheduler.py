"""Nightly scheduler — runs the report + optional paper trades at 8:30 PM CT."""

import os
import datetime as dt
import time

import pytz
import schedule

from src.config import (
    SCHEDULE_HOUR,
    SCHEDULE_MINUTE,
    SCHEDULE_TIMEZONE,
    WATCHLIST,
)
from src.report_generator import build_full_report
from src.strategy import generate_trade_ideas, manage_open_positions


REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports")


def _ensure_reports_dir() -> None:
    os.makedirs(REPORTS_DIR, exist_ok=True)


def _save_report(text: str) -> str:
    _ensure_reports_dir()
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    path = os.path.join(REPORTS_DIR, f"report_{stamp}.txt")
    with open(path, "w") as f:
        f.write(text)
    return path


def nightly_job(auto_trade: bool = False) -> None:
    """Run the full nightly pipeline.

    1. Generate the stock report (prices, news, S/R, trends).
    2. Manage existing open positions (close broken trends).
    3. Optionally generate and submit new paper trade ideas.
    4. Save the report to disk.
    """
    print(f"\n{'#'*60}")
    print(f"# NIGHTLY JOB STARTED at {dt.datetime.now()}")
    print(f"{'#'*60}\n")

    # 1. Report
    report = build_full_report(WATCHLIST)
    print(report)

    # 2. Position management
    print("\n--- POSITION MANAGEMENT ---")
    actions = manage_open_positions(WATCHLIST)
    if actions:
        for a in actions:
            print(a)
        report += "\n\nPOSITION MANAGEMENT:\n" + "\n".join(actions)
    else:
        print("  No positions to manage (or Alpaca not connected).")

    # 3. Trade ideas
    print("\n--- TRADE IDEAS ---")
    ideas = generate_trade_ideas(WATCHLIST, dry_run=(not auto_trade))
    if ideas:
        for idea in ideas:
            line = (
                f"  {idea.side.upper()} {idea.shares} {idea.symbol} "
                f"@ ~${idea.entry_price:.2f}  TP=${idea.take_profit:.2f}  "
                f"SL=${idea.stop_loss:.2f}  [{idea.trade_type}]"
            )
            print(line)
            print(f"    Rationale: {idea.rationale}")
        idea_lines = []
        for idea in ideas:
            idea_lines.append(
                f"  {idea.side.upper()} {idea.shares} {idea.symbol} "
                f"@ ~${idea.entry_price:.2f}  TP=${idea.take_profit:.2f}  "
                f"SL=${idea.stop_loss:.2f}  [{idea.trade_type}]\n"
                f"    {idea.rationale}"
            )
        report += "\n\nTRADE IDEAS:\n" + "\n".join(idea_lines)
        if not auto_trade:
            report += "\n  (dry run — orders NOT submitted)"
    else:
        print("  No setups met entry criteria tonight.")

    # 4. Save
    path = _save_report(report)
    print(f"\nReport saved to: {path}")


def run_scheduler(auto_trade: bool = False) -> None:
    """Start the scheduler loop. Blocks forever.

    The job fires at SCHEDULE_HOUR:SCHEDULE_MINUTE in SCHEDULE_TIMEZONE
    every day.
    """
    tz = pytz.timezone(SCHEDULE_TIMEZONE)
    target_time = f"{SCHEDULE_HOUR:02d}:{SCHEDULE_MINUTE:02d}"

    print(f"Scheduler started. Will run nightly at {target_time} {SCHEDULE_TIMEZONE}.")
    print(f"Watchlist: {', '.join(WATCHLIST)}")
    print(f"Auto-trade: {auto_trade}")
    print("Press Ctrl+C to stop.\n")

    # schedule library works in local time, so convert
    def _job():
        now_ct = dt.datetime.now(tz)
        print(f"[{now_ct.strftime('%Y-%m-%d %H:%M %Z')}] Running nightly job...")
        nightly_job(auto_trade=auto_trade)

    schedule.every().day.at(target_time).do(_job)

    while True:
        schedule.run_pending()
        time.sleep(30)
