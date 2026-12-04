# Kronos Phase 3 results

3430 forecasts · 98 tickers · 35 dates (2025-07-01 → 2026-11-05) · 50 shard files

## 1. RankIC (lean vs actual 10-day return, per date)

| Signal | mean RankIC | t-stat | % dates > 0 |
|---|---|---|---|
| Kronos lean | +0.0105 | +0.35 | 57% |
| 20d momentum | +0.0081 | +0.28 | 60% |
| Mean reversion (−dist400) | -0.0157 | -0.45 | 54% |

Avg rank correlation of Kronos lean with the mean-reversion signal: +0.72 (near +1 = Kronos ≈ 'bounce back to the 400-day average').

## 2. Do UP leans come true?

- All forecasts: up after 10d 51.9% (n=3430)
- Kronos UP leans: up after 10d 56.4% (n=1004)
- Kronos DOWN leans: up after 10d 49.4% (n=2229)

## 3. By lean quintile (per date; Q5 = most bullish)

| Quintile | n | avg lean | avg 10d return | up after 10d | +5% before −3% | −3% first |
|---|---|---|---|---|---|---|
| Q1 | 700 | -21.3% | +0.28% | 48.0% | 28.7% | 55.6% |
| Q2 | 665 | -7.0% | +0.56% | 52.6% | 30.4% | 46.5% |
| Q3 | 700 | -2.6% | +0.28% | 51.7% | 30.3% | 50.1% |
| Q4 | 665 | +0.4% | +0.73% | 54.6% | 33.1% | 48.3% |
| Q5 | 700 | +7.6% | +0.26% | 52.6% | 33.4% | 53.1% |
| All | 3430 | -4.6% | +0.42% | 51.9% | 31.2% | 50.8% |

Kronos path spread vs realized vol: median 1.6× too narrow (25–75%: 1.1×–2.3×). Calendar mismatches: 0.

## Verdict (criteria fixed before the run)

1. RankIC > 0 with t ≥ 2: FAIL (+0.0105, t +0.35)
2. Top-20% +5%-before-−3% ≥ all + 5 pts: FAIL (33.4% vs 31.2%, +2.3 pts)
3. Beats momentum and mean reversion: PASS

**NO EDGE — criteria not met**

## Follow-up checks (exploratory, run after the verdict; not part of the pass criteria)

- **UP leans within the same date:** +1.4 pts vs that date's base rate (t +0.93, 35 dates). The raw 56.4% vs 51.9% came mostly from UP leans clustering on dates when the whole market rose.
- **DOWN leans within the same date:** −1.5 pts (t −2.04). That's borderline, it's one of several looks taken after the fact, and it can't be used for bullish-only call trades.
- **Bearish bias:** 65% of leans were DOWN, and the average lean was −4.61% vs an average actual 10d move of +0.42%. Typical lean size is 4.7% vs a typical actual move of 3.7%.
- **What the lean mostly is:** its rank correlation with "distance below the 400-day average" is +0.72, so Kronos largely forecasts a return to the long-run mean, and in a rising market that produces persistent DOWN calls.
- **Precision:** Kronos RankIC is +0.0105 ± 0.059 (95%), so a large edge is ruled out (upper bound +0.07). The paper's tiny edge (RankIC 0.025–0.06) is not ruled out, but an effect that small is not usable for 1–2 week single-stock calls.
- **Coverage:** 98 tickers × 35 dates = 3,430 forecasts. AES was skipped (Yahoo returns 1 bar) and so was HONA (too little history). There were 0 calendar mismatches.

Run: GitHub Actions 47231431441 (2026-12-03), 50 shards, 50 paths per forecast, Kronos-small @901c26c, forecast dates every 10 sessions 2025-07-01 → 2026-11-05. Note: the analyzer's criterion 3 reads PASS, but all three signals are statistically zero, so beating them means nothing.
