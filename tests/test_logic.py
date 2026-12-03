from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from forecaster import request as rq
from forecaster.market_calendar import is_session, last_completed_session, next_sessions
from forecaster.stats import base_rate, race, summarize

NY = ZoneInfo("America/New_York")


# ── calendar ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("day", ["2026-11-26", "2026-12-25", "2027-01-01", "2026-04-03",
                                 "2026-06-19", "2026-07-03", "2027-01-18", "2026-09-07"])
def test_holidays_closed(day):
    # Thanksgiving, Christmas, New Year, Good Friday 2026, Juneteenth,
    # July 4 2026 (Sat) observed Fri Jul 3, MLK 2027, Labor Day
    assert not is_session(pd.Timestamp(day))


@pytest.mark.parametrize("day", ["2026-11-27", "2026-12-24", "2026-12-03", "2026-07-06"])
def test_open_days(day):
    assert is_session(pd.Timestamp(day))


def test_next_sessions_skip_christmas_and_weekend():
    s = next_sessions(pd.Timestamp("2026-12-23"), 3)
    assert [d.strftime("%m-%d") for d in s] == ["12-24", "12-28", "12-29"]


def test_last_completed_session():
    assert last_completed_session(datetime(2026, 12, 3, 10, 45, tzinfo=NY)) == pd.Timestamp("2026-12-02")
    assert last_completed_session(datetime(2026, 12, 3, 16, 20, tzinfo=NY)) == pd.Timestamp("2026-12-03")
    assert last_completed_session(datetime(2026, 12, 5, 12, 0, tzinfo=NY)) == pd.Timestamp("2026-12-04")  # Sat
    assert last_completed_session(datetime(2026, 11, 27, 9, 0, tzinfo=NY)) == pd.Timestamp("2026-11-25")  # day after Thanksgiving, pre-close


# ── race ───────────────────────────────────────────────────────────────────
def test_race_order_and_ties():
    hi = np.array([[100, 106, 100],   # up on day 2
                   [100, 100, 100],   # neither
                   [106, 100, 100],   # up and down same day -> down
                   [100, 100, 100]])
    lo = np.array([[99, 99, 90],
                   [99, 99, 99],
                   [96, 99, 99],
                   [96, 99, 99]])     # down day 1
    r = race(hi, lo, up_level=105, down_level=97)
    assert (r.up_first, r.down_first, r.neither) == (0.25, 0.5, 0.25)


def test_summarize_signs():
    # 4 paths, 2 days, OHLC; last close 100
    p = np.zeros((4, 2, 4))
    for i, c in enumerate([90, 99, 101, 110]):
        p[i, :, :] = c
    s = summarize(p, 100.0, 5, 3)
    assert s.p_up_end == 0.5 and s.p_up_mid == 0.5
    assert s.race.up_first == 0.25 and s.race.down_first == 0.25   # 110 up, 90 down; 99/101 neither
    assert s.close_p10 < 100 < s.close_p90


def test_base_rate_monotone_series():
    idx = pd.bdate_range("2024-01-01", periods=60)
    c = np.linspace(100, 160, 60)                       # always rising ~0.85%/day
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)
    br = base_rate(df, horizon=10, up_pct=5, down_pct=3)
    assert br.p_up_end == 1.0 and br.race.down_first == 0.0
    assert br.windows == 50


# ── parsing ────────────────────────────────────────────────────────────────
def test_parse_full():
    r = rq.parse("/kronos nvda, brk.b 5d +6 -4")
    assert r.tickers == ["NVDA", "BRK-B"] and r.horizon == 5 and r.up == 6 and r.down == 4


def test_parse_defaults_and_errors():
    r = rq.parse("/kronos AAPL")
    assert (r.horizon, r.up, r.down) == (10, 5.0, 3.0)
    for bad in ["/kronos", "/kronos A B C D E F", "/kronos AAPL 40d", "/kronos $(rm)"]:
        with pytest.raises(rq.RequestError):
            rq.parse(bad)


# ── layout A: spread check, history range, message ─────────────────────────
from forecaster.message import format_forecast
from forecaster.stats import spread_check


def test_spread_check_ratio():
    idx = pd.bdate_range("2024-01-01", periods=30)
    rets = np.tile([0.02, -0.02], 15)[:29]                 # daily log-ret sd ~0.02
    c = 100 * np.exp(np.concatenate([[0], np.cumsum(rets)]))
    df = pd.DataFrame({"close": c}, index=idx)
    paths = np.zeros((2, 10, 4))
    paths[0, -1, 3] = c[-1] * np.exp(0.01)
    paths[1, -1, 3] = c[-1] * np.exp(-0.01)                # model sd = 0.01
    sp = spread_check(paths, df, horizon=10, last_close=c[-1])
    assert abs(sp.model_sd - 0.01) < 1e-9
    assert sp.realized_sd > 0.06 and sp.ratio > 6           # 0.02*sqrt(10)=0.063


def test_base_rate_return_range():
    idx = pd.bdate_range("2024-01-01", periods=60)
    c = np.linspace(100, 160, 60)
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)
    br = base_rate(df, horizon=10, up_pct=5, down_pct=3)
    assert 0 < br.ret_p10 < br.ret_p90                      # always up -> both positive


def test_message_has_no_kronos_probabilities_and_signs():
    p = np.zeros((4, 10, 4))
    for i, c in enumerate([104, 105, 106, 107]):
        p[i, :, :] = c                                       # all paths above 100 -> UP
    s = summarize(p, 100.0, 5, 3)
    idx = pd.bdate_range("2024-01-01", periods=60)
    c = np.linspace(100, 130, 60)
    df = pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)
    br = base_rate(df, 10, 5, 3)
    from forecaster.stats import Spread
    msg = format_forecast("AT&T", pd.Timestamp("2026-12-02"), s, br, Spread(0.01, 0.05, 5.0),
                          5, 3, [], "Kronos-small", 400)
    kronos_part = msg.split("own history")[0]
    assert "UP" in kronos_part and "+5.5%" in kronos_part    # median of 104..107 = 105.5
    assert "Up after" not in kronos_part                     # no path-count odds for Kronos
    assert "5.0× narrower" in msg
    assert "AT&amp;T" in msg and "AT&T" not in msg           # escaped for Telegram HTML
    assert "≈5 independent 10-day periods" in msg             # 50 windows // 10


def test_history_noise():
    from forecaster.message import history_noise_pts
    assert history_noise_pts(500, 10) == (50, 14)             # 1.96*sqrt(.25/50)=0.1386
    assert history_noise_pts(500, 5) == (100, 10)             # 1.96*sqrt(.25/100)=0.098
