"""Configuration for the stock news scheduler and paper trading system."""

import os
from dotenv import load_dotenv

load_dotenv()

# Alpaca Paper Trading
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")
ALPACA_BASE_URL = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets")

# Optional news API
NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# Watchlist — the symbols you swing trade
WATCHLIST = [
    "AAPL", "NVDA", "MU", "UNH", "TSLA", "MSTR", "AMD", "MSFT",
    "AMZN", "TSM", "BIDU", "PLTR", "XLB", "SLV", "SIL", "PAAS",
    "AG", "CDE", "SVM",
]
# Note: SILJ is an ETF that may not be available on Alpaca or yfinance
# under that exact ticker. SIL is used as the primary silver miners ETF.
# You can add "SILJ" back if your data source supports it.

# Schedule — 8:30 PM Central Time daily
SCHEDULE_HOUR = 20
SCHEDULE_MINUTE = 30
SCHEDULE_TIMEZONE = "US/Central"

# Technical analysis lookback periods
SHORT_MA_PERIOD = 10       # short moving average (swing)
MEDIUM_MA_PERIOD = 20      # medium moving average
LONG_MA_PERIOD = 50        # long moving average (trend)
EXTRA_LONG_MA_PERIOD = 200 # very long term trend

RSI_PERIOD = 14
ATR_PERIOD = 14

# Trend strength thresholds
ADX_TREND_THRESHOLD = 25   # ADX above this = trending

# How many calendar days of price history to pull for analysis
HISTORY_DAYS = 365

# Minimum dollar move you care about for swing setups
MIN_DOLLAR_MOVE = 10.0

# Paper trading position sizing
DEFAULT_POSITION_PCT = 0.05  # 5% of portfolio per trade
MAX_POSITIONS = 10
