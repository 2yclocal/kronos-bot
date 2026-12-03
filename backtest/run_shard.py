#!/usr/bin/env python3
"""Phase 3 backtest shard: Kronos lean vs realized outcomes, point-in-time.

For each ticker in this shard and each forecast date t (every STEP NYSE sessions
from --start), feed Kronos the 400 daily bars ENDING at t (nothing after t),
sample N paths, and record the lean (median 10d close / close_t - 1). Then record
what actually happened over the next 10 sessions, plus two free baselines
computed from the same pre-t data. Rows are flushed as they finish, so a timed-out
job still leaves its partial results in the artifact.

    python backtest/run_shard.py --shard 0 --shards 50 --paths 50 --start 2025-07-01 --out r.csv
"""
import argparse
import csv
import os
import sys
import time
import zlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import torch
import yfinance as yf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from forecaster.engine import get_predictor                       # eval() applied there
from forecaster.market_calendar import SESSION, last_completed_session, next_sessions

LOOKBACK, HORIZON, UP, DOWN = 400, 10, 0.05, 0.03
NY = ZoneInfo("America/New_York")
FIELDS = ["ticker", "date", "close", "lean", "model_sd", "lean_p10", "lean_p90",
          "ret5", "ret10", "race", "mom20", "dist400", "rv20", "cal_mismatch", "secs"]


def load_universe() -> list[str]:
    with open(os.path.join(ROOT, "backtest", "universe.txt")) as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def fetch(ticker: str, cutoff: pd.Timestamp) -> pd.DataFrame:
    raw = yf.download(ticker, start="2022-01-01", end=(cutoff + timedelta(days=1)).strftime("%Y-%m-%d"),
                      interval="1d", auto_adjust=True, progress=False, threads=False)
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    df = raw.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df[df.index <= cutoff]                                     # completed bars only
    if len(df) >= 20 and df.index.to_series().diff().dt.days.median() > 3:
        raise RuntimeError(f"{ticker}: not daily bars")
    return df


def race(hi, lo, base) -> str:
    for h, l in zip(hi, lo):
        if l <= base * (1 - DOWN):          # same-day touch of both -> down first (conservative)
            return "down"
        if h >= base * (1 + UP):
            return "up"
    return "neither"


def build_items(ticker, df, dates):
    items, skipped = [], 0
    for t in dates:
        if t not in df.index:
            skipped += 1
            continue
        hist = df.loc[:t]
        fut = df.loc[df.index > t].iloc[:HORIZON]
        if len(hist) < LOOKBACK or len(fut) < HORIZON:
            skipped += 1
            continue
        ctx = hist.iloc[-LOOKBACK:]
        assert ctx.index[-1] == t and fut.index[0] > t            # point-in-time guard
        y_ts = next_sessions(t, HORIZON)
        c = hist["close"].to_numpy()
        items.append(dict(
            ticker=ticker, t=t, ctx=ctx, y_ts=y_ts, fut=fut,
            mom20=c[-1] / c[-21] - 1,
            dist400=c[-1] / ctx["close"].mean() - 1,
            rv20=float(np.std(np.diff(np.log(c[-21:])), ddof=1) * np.sqrt(HORIZON)),
            cal_mismatch=int(not np.array_equal(y_ts.values, fut.index.values)),
        ))
    return items, skipped


def run_items(items, paths, writer, fh, chunk_series=200):
    pred = get_predictor()
    per_call = max(1, chunk_series // paths)
    for i in range(0, len(items), per_call):
        batch = items[i:i + per_call]
        t0 = time.time()
        df_list, xs, ys = [], [], []
        for it in batch:
            feats = it["ctx"][["open", "high", "low", "close", "volume"]].reset_index(drop=True)
            df_list += [feats] * paths
            xs += [pd.Series(it["ctx"].index)] * paths
            ys += [pd.Series(it["y_ts"])] * paths
        out = pred.predict_batch(df_list=df_list, x_timestamp_list=xs, y_timestamp_list=ys,
                                 pred_len=HORIZON, T=1.0, top_p=0.9, sample_count=1, verbose=False)
        secs = (time.time() - t0) / len(batch)
        for k, it in enumerate(batch):
            p = np.stack([d[["open", "high", "low", "close"]].to_numpy() for d in out[k * paths:(k + 1) * paths]])
            c_t = float(it["ctx"]["close"].iloc[-1])
            end = p[:, -1, 3]
            f = it["fut"]
            writer.writerow(dict(
                ticker=it["ticker"], date=it["t"].date().isoformat(), close=round(c_t, 4),
                lean=np.median(end) / c_t - 1,
                model_sd=float(np.std(np.log(end / c_t))),
                lean_p10=np.percentile(end, 10) / c_t - 1, lean_p90=np.percentile(end, 90) / c_t - 1,
                ret5=f["close"].iloc[4] / c_t - 1, ret10=f["close"].iloc[-1] / c_t - 1,
                race=race(f["high"].to_numpy(), f["low"].to_numpy(), c_t),
                mom20=it["mom20"], dist400=it["dist400"], rv20=it["rv20"],
                cal_mismatch=it["cal_mismatch"], secs=round(secs, 1),
            ))
        fh.flush()
        print(f"  {batch[0]['ticker']} {batch[0]['t'].date()}..: {len(batch)} forecasts, {secs:.1f}s each", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--paths", type=int, default=50)
    ap.add_argument("--start", default="2025-07-01")
    ap.add_argument("--end", default="")           # last forecast date allowed (default: as late as outcomes exist)
    ap.add_argument("--step", type=int, default=10)
    ap.add_argument("--limit", type=int, default=0, help="max forecasts in this shard (pilot)")
    ap.add_argument("--out", default="results.csv")
    a = ap.parse_args()

    torch.set_num_threads(os.cpu_count() or 4)
    cutoff = last_completed_session(datetime.now(NY))
    end = pd.Timestamp(a.end) if a.end else cutoff
    grid = pd.date_range(a.start, end, freq=SESSION)[::a.step]
    tickers = load_universe()[a.shard::a.shards]
    print(f"shard {a.shard}/{a.shards}: {tickers} · {len(grid)} dates {grid[0].date()}..{grid[-1].date()} · "
          f"{a.paths} paths · data cutoff {cutoff.date()}", flush=True)

    with open(a.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        done = 0
        for tk in tickers:
            try:
                df = fetch(tk, cutoff)
            except Exception as e:
                print(f"{tk}: fetch failed: {e}", flush=True)
                continue
            items, skipped = build_items(tk, df, grid)
            if a.limit:
                items = items[: max(0, a.limit - done)]
            print(f"{tk}: {len(df)} bars, {len(items)} forecasts, {skipped} dates skipped", flush=True)
            torch.manual_seed(zlib.crc32(tk.encode()))
            np.random.seed(zlib.crc32(tk.encode()) % 2**32)
            run_items(items, a.paths, w, fh)
            done += len(items)
            if a.limit and done >= a.limit:
                break
    print(f"shard {a.shard} done: {done} forecasts", flush=True)


if __name__ == "__main__":
    main()
