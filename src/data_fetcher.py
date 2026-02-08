"""Fetch price history and news for each watchlist symbol."""

import datetime as dt
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

from src.config import HISTORY_DAYS


def fetch_price_history(symbol: str, days: int = HISTORY_DAYS) -> Optional[pd.DataFrame]:
    """Download daily OHLCV data from Yahoo Finance.

    Returns a DataFrame with columns:
        Open, High, Low, Close, Volume
    indexed by date, or None on failure.
    """
    try:
        end = dt.datetime.now()
        start = end - dt.timedelta(days=days)
        ticker = yf.Ticker(symbol)
        df = ticker.history(start=start, end=end, interval="1d")
        if df.empty:
            print(f"  [WARN] No price data for {symbol}")
            return None
        # Keep only what we need
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df
    except Exception as exc:
        print(f"  [ERROR] fetching price data for {symbol}: {exc}")
        return None


def fetch_intraday(symbol: str, period: str = "5d", interval: str = "15m") -> Optional[pd.DataFrame]:
    """Fetch intraday data for near-term support/resistance detection."""
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        if df.empty:
            return None
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        return df
    except Exception as exc:
        print(f"  [ERROR] fetching intraday for {symbol}: {exc}")
        return None


def fetch_news_yfinance(symbol: str) -> list[dict]:
    """Pull recent news headlines from Yahoo Finance (free, no key needed)."""
    try:
        ticker = yf.Ticker(symbol)
        news = ticker.news or []
        results = []
        for item in news[:8]:  # limit to 8 most recent
            results.append({
                "title": item.get("title", ""),
                "publisher": item.get("publisher", ""),
                "link": item.get("link", ""),
                "published": item.get("providerPublishTime", ""),
            })
        return results
    except Exception as exc:
        print(f"  [ERROR] fetching news for {symbol}: {exc}")
        return []


def get_closing_price(df: pd.DataFrame) -> float:
    """Return the most recent closing price from a price DataFrame."""
    if df is None or df.empty:
        return np.nan
    return float(df["Close"].iloc[-1])
