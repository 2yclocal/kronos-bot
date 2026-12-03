"""All tunables in one place. Env vars override (handy for experiments)."""
import os


def _env(name: str, default, cast=str):
    val = os.environ.get(name)
    return cast(val) if val not in (None, "") else default


# Model: Kronos-small + base tokenizer, pinned to the revisions the upstream
# regression tests verify (tests/test_kronos_regression.py @ 67b630e).
MODEL_ID = _env("KRONOS_MODEL", "NeoQuasar/Kronos-small")
MODEL_REVISION = _env("KRONOS_MODEL_REVISION", "901c26c1332695a2a8f243eb2f37243a37bea320")
TOKENIZER_ID = _env("KRONOS_TOKENIZER", "NeoQuasar/Kronos-Tokenizer-base")
TOKENIZER_REVISION = _env("KRONOS_TOKENIZER_REVISION", "0e0117387f39004a9016484a186a908917e22426")
MAX_CONTEXT = 512                 # hard limit for Kronos-small/base

# Forecast
LOOKBACK = _env("KRONOS_LOOKBACK", 400, int)      # daily bars fed to the model (~1.6 years)
MIN_BARS = 120                                    # refuse below this
PATHS = _env("KRONOS_PATHS", 200, int)            # independent sampled paths
CHUNK = _env("KRONOS_CHUNK", 100, int)            # paths per predict_batch call (memory)
TEMPERATURE = 1.0
TOP_P = _env("KRONOS_TOP_P", 0.9, float)
SEED = 1234                                       # same data -> same answer (no re-rolling)

# Data
HISTORY_CALENDAR_DAYS = 1100      # ~750 sessions: lookback + base-rate history
CLOSE_SETTLE_ET = (16, 15)        # today's bar is treated as final only after 16:15 ET
