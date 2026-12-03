"""Parse '/kronos NVDA AMD 5d +6 -4'. Pure stdlib: the Render bot imports this."""
import re
from dataclasses import dataclass

HORIZON = 10
HORIZON_MAX = 20
UP_PCT = 5.0
DOWN_PCT = 3.0
MAX_TICKERS = 5
_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")


class RequestError(ValueError):
    pass


@dataclass
class Request:
    tickers: list
    horizon: int = HORIZON
    up: float = UP_PCT
    down: float = DOWN_PCT


def normalize_ticker(raw: str) -> str:
    t = raw.strip().upper().replace(".", "-")   # BRK.B -> BRK-B (Yahoo style)
    t = re.sub(r"-TO$", ".TO", t)               # keep TSX suffix
    if not _TICKER_RE.match(t):
        raise RequestError(f"'{raw}' doesn't look like a ticker")
    return t


def parse(text: str) -> Request:
    tokens = text.replace(",", " ").split()
    if tokens and tokens[0].startswith("/"):
        tokens = tokens[1:]
    req = Request(tickers=[])
    for tok in tokens:
        if m := re.fullmatch(r"(\d{1,2})d", tok, re.I):
            req.horizon = int(m.group(1))
        elif m := re.fullmatch(r"\+(\d+(?:\.\d+)?)%?", tok):
            req.up = float(m.group(1))
        elif m := re.fullmatch(r"[-−](\d+(?:\.\d+)?)%?", tok):
            req.down = float(m.group(1))
        else:
            t = normalize_ticker(tok)
            if t not in req.tickers:
                req.tickers.append(t)
    if not req.tickers:
        raise RequestError("Include at least one ticker, e.g. /kronos NVDA")
    if len(req.tickers) > MAX_TICKERS:
        raise RequestError(f"Up to {MAX_TICKERS} tickers per request")
    if not 1 <= req.horizon <= HORIZON_MAX:
        raise RequestError(f"Horizon must be 1–{HORIZON_MAX} trading days")
    if not (0.5 <= req.up <= 50 and 0.5 <= req.down <= 50):
        raise RequestError("Levels must be between 0.5% and 50%")
    return req
