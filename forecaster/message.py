"""Telegram HTML for one forecast (layout A, chosen 2026-12-03).

Kronos is shown only as a LEAN (median path) plus how narrow its range is
versus the stock's real volatility. Path-count percentages are NOT shown:
the paths are 2–5x too narrow, so counting them overstates confidence.
Probabilities come only from the stock's own history (real frequencies)
until Phase 3 calibrates the lean. Everything user-visible is escaped.
"""
import html
import math

from .stats import BaseRate, Spread, Summary

FLAT_PCT = 0.5          # |median move| below this is called "flat" (labeling only)
NARROW_RATIO = 1.5      # warn when real volatility exceeds Kronos's spread by this factor


def _p(x: float) -> str:
    """History frequencies, rounded to 5%. Windows overlap, so precision is set by
    the ~windows/horizon independent periods (see history_noise_pts), not the count."""
    return f"{int(round(x * 20)) * 5}%"


def _pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def _px(v: float, ref: float) -> str:
    return f"${v:,.2f} ({_pct(v / ref - 1)})"


def history_noise_pts(windows: int, horizon: int) -> tuple[int, int]:
    """(independent periods, 95% half-width in pts at p=0.5). Overlapping windows
    share all but one day, so 500 ten-day windows hold only ~50 independent periods."""
    n_eff = max(1, windows // horizon)
    return n_eff, round(1.96 * math.sqrt(0.25 / n_eff) * 100)


def _lean(move: float) -> str:
    if abs(move) * 100 < FLAT_PCT:
        return "➖ FLAT"
    return "⬆️ UP" if move > 0 else "⬇️ DOWN"


def format_forecast(ticker: str, last_date, s: Summary, br: BaseRate | None, sp: Spread,
                    up_pct: float, down_pct: float, notes: list, model_name: str,
                    context_bars: int) -> str:
    t = html.escape(ticker)
    L = s.last_close
    move = s.close_p50 / L - 1
    up_s, dn_s = f"+{up_pct:g}%", f"−{down_pct:g}%"
    lines = [
        f"🔮 <b>{t}</b> — Kronos {s.horizon}-day lean",
        f"As of close {last_date:%a %b %-d} · ${L:,.2f}",
        "⚠️ <i>UNVALIDATED — model opinion, not a trade signal</i>",
        "",
        f"<b>Kronos lean: {_lean(move)} {_pct(move)}</b>",
        f"Median {s.horizon}d close {_px(s.close_p50, L)}",
        f"Kronos range 10–90%: {_pct(s.close_p10 / L - 1)} → {_pct(s.close_p90 / L - 1)}",
    ]
    if sp.ratio >= NARROW_RATIO:
        lines.append(
            f"⚠️ That range is {sp.ratio:.1f}× narrower than {t}'s last-20-day moves "
            f"(±{sp.model_sd * 100:.1f}% vs ±{sp.realized_sd * 100:.1f}% over {s.horizon}d) "
            f"— read the lean as direction only, not odds."
        )
    if br is not None:
        lines += [
            "",
            f"<b>{t}'s own history</b> — real odds ({br.windows} windows since {br.first_date:%b %Y})",
            f"Up after {s.mid}d / {s.horizon}d:  {_p(br.p_up_mid)} / {_p(br.p_up_end)}",
            f"{up_s} before {dn_s}:  {_p(br.race.up_first)} · {dn_s} first {_p(br.race.down_first)}"
            f" · neither {_p(br.race.neither)}",
            f"{s.horizon}d move 10–90%:  {_pct(br.ret_p10)} → {_pct(br.ret_p90)}",
        ]
        n_eff, noise = history_noise_pts(br.windows, s.horizon)
        lines.append(f"<i>≈{n_eff} independent {s.horizon}-day periods — gaps under ~{noise} pts are noise</i>")
    lines.append("")
    for n in notes:
        lines.append(html.escape(n))
    lines.append(
        f"<i>{html.escape(model_name)} · {s.n_paths} paths · {context_bars}-bar context · "
        f"Yahoo daily adj. · same-day touch of both levels counts as {dn_s} first · "
        f"lean not yet backtested (Phase 3)</i>"
    )
    return "\n".join(lines)


def format_error(ticker: str, err: str) -> str:
    return f"⚠️ <b>{html.escape(ticker)}</b> — no forecast\n{html.escape(err)}"
