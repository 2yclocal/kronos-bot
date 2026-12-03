"""Turn paths (and the stock's own history) into the numbers on the phone."""
from dataclasses import dataclass

import numpy as np


@dataclass
class Race:
    up_first: float
    down_first: float
    neither: float


def race(highs: np.ndarray, lows: np.ndarray, up_level: float, down_level: float) -> Race:
    """Which level is touched first, per path. highs/lows: (n, h).

    A day that touches both counts as down-first: daily bars can't show the
    intraday order, so we take the conservative reading for a long call.
    """
    hit_up = highs >= up_level
    hit_dn = lows <= down_level
    n, h = highs.shape
    big = h + 1
    first_up = np.where(hit_up.any(1), hit_up.argmax(1), big)
    first_dn = np.where(hit_dn.any(1), hit_dn.argmax(1), big)
    up = (first_up < first_dn).sum()
    dn = ((first_dn <= first_up) & (first_dn < big)).sum()
    return Race(up / n, dn / n, (n - up - dn) / n)


@dataclass
class Summary:
    last_close: float
    horizon: int
    mid: int                      # the shorter checkpoint (5d when horizon is 10)
    p_up_mid: float
    p_up_end: float
    close_p10: float
    close_p50: float
    close_p90: float
    max_high_p50: float
    min_low_p50: float
    race: Race
    n_paths: int


def summarize(paths: np.ndarray, last_close: float, up_pct: float, down_pct: float) -> Summary:
    n, h, _ = paths.shape
    mid = min(5, h)
    closes = paths[..., 3]
    end = closes[:, -1]
    p10, p50, p90 = np.percentile(end, [10, 50, 90])
    return Summary(
        last_close=last_close, horizon=h, mid=mid,
        p_up_mid=float((closes[:, mid - 1] > last_close).mean()),
        p_up_end=float((end > last_close).mean()),
        close_p10=float(p10), close_p50=float(p50), close_p90=float(p90),
        max_high_p50=float(np.median(paths[..., 1].max(1))),
        min_low_p50=float(np.median(paths[..., 2].min(1))),
        race=race(paths[..., 1], paths[..., 2],
                  last_close * (1 + up_pct / 100), last_close * (1 - down_pct / 100)),
        n_paths=n,
    )


@dataclass
class BaseRate:
    p_up_mid: float
    p_up_end: float
    race: Race
    windows: int
    first_date: object
    ret_p10: float                # 10th / 90th percentile of actual horizon returns
    ret_p90: float


def base_rate(df, horizon: int, up_pct: float, down_pct: float, max_windows: int = 500) -> BaseRate:
    """Same questions asked of the stock's actual past: every start day in the
    last `max_windows` sessions whose full horizon has already played out."""
    c = df["close"].to_numpy()
    hi = df["high"].to_numpy()
    lo = df["low"].to_numpy()
    mid = min(5, horizon)
    starts = np.arange(max(0, len(c) - horizon - max_windows), len(c) - horizon)
    if len(starts) == 0:
        return None
    idx = starts[:, None] + np.arange(1, horizon + 1)[None, :]
    base = c[starts]
    # Per-window levels differ, so normalize highs/lows by the start close.
    rel_hi = hi[idx] / base[:, None]
    rel_lo = lo[idx] / base[:, None]
    r = race(rel_hi, rel_lo, 1 + up_pct / 100, 1 - down_pct / 100)
    return BaseRate(
        p_up_mid=float((c[starts + mid] > base).mean()),
        p_up_end=float((c[starts + horizon] > base).mean()),
        race=r, windows=len(starts), first_date=df.index[starts[0]],
        ret_p10=float(np.percentile(c[starts + horizon] / base - 1, 10)),
        ret_p90=float(np.percentile(c[starts + horizon] / base - 1, 90)),
    )


@dataclass
class Spread:
    model_sd: float               # sd of log(close_h / last) across Kronos paths
    realized_sd: float            # last-20-session daily log-return sd x sqrt(horizon)
    ratio: float                  # realized / model; >1 means Kronos is too narrow


def spread_check(paths: np.ndarray, df, horizon: int, last_close: float, window: int = 20) -> Spread:
    """Kronos paths come out far narrower than real volatility (NVDA ~5x, SPY ~2x
    on 2026-12-03), so path counts are not probabilities. This measures by how much."""
    model_sd = float(np.std(np.log(paths[:, -1, 3] / last_close)))
    r = np.diff(np.log(df["close"].to_numpy()[-(window + 1):]))
    realized_sd = float(np.std(r, ddof=1) * np.sqrt(horizon))
    ratio = realized_sd / model_sd if model_sd > 0 else float("inf")
    return Spread(model_sd, realized_sd, ratio)
