"""Kronos wrapper: N independent sampled paths for one daily series."""
import os
import sys

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from model import Kronos, KronosPredictor, KronosTokenizer  # vendored upstream @67b630e

from . import config
from .market_calendar import next_sessions

_PREDICTOR = None


def _device() -> str:
    want = os.environ.get("KRONOS_DEVICE", "cpu")
    if want == "mps" and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def get_predictor() -> KronosPredictor:
    global _PREDICTOR
    if _PREDICTOR is None:
        torch.set_num_threads(os.cpu_count() or 4)
        tok = KronosTokenizer.from_pretrained(config.TOKENIZER_ID, revision=config.TOKENIZER_REVISION)
        mdl = Kronos.from_pretrained(config.MODEL_ID, revision=config.MODEL_REVISION)
        # from_pretrained leaves training mode on -> dropout active at inference
        # (crashes on MPS, silently adds noise on CPU). Upstream README omits this.
        tok.eval()
        mdl.eval()
        _PREDICTOR = KronosPredictor(mdl, tok, device=_device(), max_context=config.MAX_CONTEXT)
    return _PREDICTOR


def forecast_paths(df: pd.DataFrame, horizon: int, n_paths: int = config.PATHS,
                   lookback: int = config.LOOKBACK, seed: int = config.SEED) -> np.ndarray:
    """Return array (n_paths, horizon, 4) of sanitized OHLC paths.

    predict() averages its samples into one path, so instead the same series
    goes through predict_batch n_paths times with sample_count=1: each copy is
    an independent draw.
    """
    ctx = df.iloc[-lookback:]
    feats = ctx[["open", "high", "low", "close", "volume"]].reset_index(drop=True)
    x_ts = pd.Series(ctx.index)
    y_ts = pd.Series(next_sessions(ctx.index[-1], horizon))

    pred = get_predictor()
    torch.manual_seed(seed)
    np.random.seed(seed)
    out = []
    left = n_paths
    while left > 0:
        k = min(config.CHUNK, left)
        dfs = pred.predict_batch(
            df_list=[feats] * k, x_timestamp_list=[x_ts] * k, y_timestamp_list=[y_ts] * k,
            pred_len=horizon, T=config.TEMPERATURE, top_p=config.TOP_P,
            sample_count=1, verbose=False,
        )
        out.extend(d[["open", "high", "low", "close"]].to_numpy() for d in dfs)
        left -= k
    paths = np.stack(out).astype(float)

    # Sampled candles are often incoherent (high below the body, low above it).
    o, h, l, c = (paths[..., i] for i in range(4))
    paths[..., 1] = np.maximum.reduce([h, o, c])
    paths[..., 2] = np.minimum.reduce([l, o, c])
    return paths
