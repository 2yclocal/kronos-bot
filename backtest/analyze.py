#!/usr/bin/env python3
"""Score Phase 3 backtest results against the criteria fixed BEFORE the run
(agreed with the user 2026-12-03, written here before any full results existed).

PASS requires all three:
  1. Mean per-date RankIC(lean, ret10) > 0 with t >= 2 across dates
  2. Top-20%-lean names hit +5% before -3% at least 5 pts more often than all names
  3. Kronos mean RankIC beats both free baselines: 20-day momentum (mom20) and
     mean reversion (-dist400, distance below the 400-day average)

    python backtest/analyze.py results_dir/
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

FLAT = 0.005


def load(d: str) -> pd.DataFrame:
    files = glob.glob(os.path.join(d, "**", "results-*.csv"), recursive=True)
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    return df.drop_duplicates(["ticker", "date"]), len(files)


def ic_by_date(df, col, sign=1.0):
    """Spearman rank correlation of signal vs realized 10d return, one value per date."""
    out = {}
    for d, g in df.groupby("date"):
        if len(g) >= 10:
            out[d] = (sign * g[col]).rank().corr(g["ret10"].rank())
    s = pd.Series(out).dropna()
    return s


def tstat(s):
    return s.mean() / (s.std(ddof=1) / np.sqrt(len(s))) if len(s) > 2 else float("nan")


def main(d):
    df, nfiles = load(d)
    df["q"] = df.groupby("date")["lean"].transform(lambda x: pd.qcut(x.rank(method="first"), 5, labels=False))
    lines = [f"# Kronos Phase 3 results\n",
             f"{len(df)} forecasts · {df.ticker.nunique()} tickers · {df.date.nunique()} dates "
             f"({df.date.min()} → {df.date.max()}) · {nfiles} shard files\n"]

    # 1. Ranking skill
    ics = {"Kronos lean": ic_by_date(df, "lean"),
           "20d momentum": ic_by_date(df, "mom20"),
           "Mean reversion (−dist400)": ic_by_date(df, "dist400", -1.0)}
    lines.append("## 1. RankIC (lean vs actual 10-day return, per date)\n")
    lines.append("| Signal | mean RankIC | t-stat | % dates > 0 |\n|---|---|---|---|")
    for k, s in ics.items():
        lines.append(f"| {k} | {s.mean():+.4f} | {tstat(s):+.2f} | {(s > 0).mean():.0%} |")
    lean_vs_mr = df.groupby("date")[["lean", "dist400"]].apply(
        lambda g: g["lean"].rank().corr((-g["dist400"]).rank())).mean()
    lines.append(f"\nAvg rank correlation of Kronos lean with the mean-reversion signal: {lean_vs_mr:+.2f} "
                 f"(near +1 = Kronos ≈ 'bounce back to the 400-day average').\n")

    # 2. Direction
    up = df[df.lean > FLAT]; dn = df[df.lean < -FLAT]
    base_up = (df.ret10 > 0).mean()
    lines.append("## 2. Do UP leans come true?\n")
    lines.append(f"- All forecasts: up after 10d {base_up:.1%} (n={len(df)})")
    lines.append(f"- Kronos UP leans: up after 10d {(up.ret10 > 0).mean():.1%} (n={len(up)})")
    lines.append(f"- Kronos DOWN leans: up after 10d {(dn.ret10 > 0).mean():.1%} (n={len(dn)})\n")

    # 3. Call-trade view by lean quintile
    lines.append("## 3. By lean quintile (per date; Q5 = most bullish)\n")
    lines.append("| Quintile | n | avg lean | avg 10d return | up after 10d | +5% before −3% | −3% first |\n|---|---|---|---|---|---|---|")
    for q, g in df.groupby("q"):
        lines.append(f"| Q{int(q) + 1} | {len(g)} | {g.lean.mean():+.1%} | {g.ret10.mean():+.2%} | "
                     f"{(g.ret10 > 0).mean():.1%} | {(g.race == 'up').mean():.1%} | {(g.race == 'down').mean():.1%} |")
    all_race = (df.race == "up").mean()
    top_race = (df[df.q == 4].race == "up").mean()
    lines.append(f"| All | {len(df)} | {df.lean.mean():+.1%} | {df.ret10.mean():+.2%} | {base_up:.1%} | "
                 f"{all_race:.1%} | {(df.race == 'down').mean():.1%} |\n")

    # Spread realism
    ratio = (df.rv20 / df.model_sd).replace([np.inf, -np.inf], np.nan).dropna()
    lines.append(f"Kronos path spread vs realized vol: median {ratio.median():.1f}× too narrow "
                 f"(25–75%: {ratio.quantile(.25):.1f}×–{ratio.quantile(.75):.1f}×). "
                 f"Calendar mismatches: {int(df.cal_mismatch.sum())}.\n")

    # Verdict
    k = ics["Kronos lean"]
    c1 = k.mean() > 0 and tstat(k) >= 2
    c2 = (top_race - all_race) >= 0.05
    c3 = k.mean() > ics["20d momentum"].mean() and k.mean() > ics["Mean reversion (−dist400)"].mean()
    lines.append("## Verdict (criteria fixed before the run)\n")
    lines.append(f"1. RankIC > 0 with t ≥ 2: {'PASS' if c1 else 'FAIL'} ({k.mean():+.4f}, t {tstat(k):+.2f})")
    lines.append(f"2. Top-20% +5%-before-−3% ≥ all + 5 pts: {'PASS' if c2 else 'FAIL'} "
                 f"({top_race:.1%} vs {all_race:.1%}, {100 * (top_race - all_race):+.1f} pts)")
    lines.append(f"3. Beats momentum and mean reversion: {'PASS' if c3 else 'FAIL'}")
    lines.append(f"\n**{'PASS — Kronos shows an edge' if (c1 and c2 and c3) else 'NO EDGE — criteria not met'}**")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ".")
