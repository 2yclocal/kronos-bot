#!/usr/bin/env python3
"""Kronos forecast -> Telegram.

    python run.py NVDA                  # forecast + send to Telegram
    python run.py NVDA AMD 5d +6 -4 --dry-run   # print instead of sending
    python run.py --from-env            # GitHub Actions: request text in KRONOS_REQUEST

Same request syntax as the phone command: tickers, optional Nd horizon,
optional +UP and -DOWN race levels (percent).
"""
import argparse
import logging
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from forecaster import config, request as rq
from forecaster.message import format_error

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("kronos")


def forecast_one(ticker: str, req: rq.Request) -> str:
    from forecaster.data import DataError, fetch_daily
    from forecaster.engine import forecast_paths
    from forecaster.message import format_forecast
    from forecaster.stats import base_rate, spread_check, summarize

    try:
        bars = fetch_daily(ticker)
    except DataError as e:
        return format_error(ticker, str(e))
    df = bars.df
    ctx = min(len(df), config.LOOKBACK)
    notes = list(bars.notes)
    if ctx < config.LOOKBACK:
        notes.append(f"short history: {ctx} bars of context (normally {config.LOOKBACK})")

    t0 = time.time()
    paths = forecast_paths(df, req.horizon, lookback=ctx)
    log.info(f"{ticker}: {len(paths)} paths x {req.horizon}d in {time.time() - t0:.1f}s")
    last = float(df["close"].iloc[-1])
    s = summarize(paths, last, req.up, req.down)
    br = base_rate(df, req.horizon, req.up, req.down)
    sp = spread_check(paths, df, req.horizon, last)
    return format_forecast(ticker, df.index[-1], s, br, sp, req.up, req.down, notes,
                           config.MODEL_ID.split("/")[-1], ctx)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("words", nargs="*")
    ap.add_argument("--from-env", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    text = os.environ.get("KRONOS_REQUEST", "") if a.from_env else " ".join(a.words)
    out = print if a.dry_run else None
    if out is None:
        from forecaster.telegram import send
        out = send

    try:
        req = rq.parse(text)
    except rq.RequestError as e:
        out(f"⚠️ {e}")
        return 1

    failed = 0
    for t in req.tickers:
        try:
            msg = forecast_one(t, req)
        except Exception as e:  # report, don't leave the phone waiting
            log.error(traceback.format_exc())
            msg = format_error(t, f"internal error: {type(e).__name__}: {str(e)[:150]}")
            failed += 1
        out(msg)
        if a.dry_run:
            print("-" * 40)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
