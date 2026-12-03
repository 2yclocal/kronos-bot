"""Daily OHLCV from Yahoo (yfinance) with the guards the other bots learned the hard way."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from . import config
from .market_calendar import last_completed_session
from .request import normalize_ticker  # noqa: F401  (re-export)

NY = ZoneInfo("America/New_York")


class DataError(Exception):
    """Data problem the user should see instead of a forecast."""


@dataclass
class Bars:
    ticker: str
    df: pd.DataFrame                    # index: session date; open high low close volume
    expected_last: pd.Timestamp
    notes: list = field(default_factory=list)


def fetch_daily(ticker: str, now_et: datetime | None = None) -> Bars:
    now_et = now_et or datetime.now(NY)
    # Explicit start/end: range=max can silently return 3-month bars.
    start = (now_et - timedelta(days=config.HISTORY_CALENDAR_DAYS)).strftime("%Y-%m-%d")
    end = (now_et + timedelta(days=1)).strftime("%Y-%m-%d")
    raw = yf.download(ticker, start=start, end=end, interval="1d",
                      auto_adjust=True, progress=False, threads=False)
    if raw is None or raw.empty:
        raise DataError(f"No data from Yahoo for {ticker} (delisted or wrong symbol?)")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)

    df = raw.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise DataError(f"{ticker}: non-positive prices in Yahoo data")

    notes = []
    expected = last_completed_session(now_et, config.CLOSE_SETTLE_ET)
    if df.index[-1] > expected:                  # today's bar before the close has settled
        df = df[df.index <= expected]
        notes.append("today's unfinished bar excluded")
    if df.empty:
        raise DataError(f"{ticker}: no completed daily bars")

    if len(df) >= 20:
        med_gap = df.index.to_series().diff().dt.days.median()
        if med_gap > 3:
            raise DataError(f"{ticker}: bars are not daily (median gap {med_gap:.0f} days)")
    if len(df) < config.MIN_BARS:
        raise DataError(f"{ticker}: only {len(df)} daily bars (need {config.MIN_BARS}+)")
    if df.index[-1] < expected:
        notes.append(f"⚠️ data stale: last bar {df.index[-1]:%b %-d}, expected {expected:%b %-d}")
    return Bars(ticker=ticker, df=df, expected_last=expected, notes=notes)
