# kronos-bot

Private Telegram bot that runs [Kronos](https://github.com/shiyu-coder/Kronos), an open-source foundation model for OHLCV candlesticks, on US daily bars and replies with a 1–20 day **lean**.

> ⚠️ **Unvalidated research tool.** Kronos's sampled paths are 2–5× narrower than real volatility, so the bot shows its median path as a direction only, and takes real odds from the stock's own history. The lean has not been backtested. This is not investment advice.

## How it works

```
Telegram /kronos NVDA  →  Render webhook (webhook_bot.py, no torch)
                       →  GitHub Actions forecast.yml (CPU torch, Kronos-small, 200 paths)
                       →  reply in Telegram (~2–5 min)
```

Commands: `/kronos NVDA`, `/kronos NVDA AMD 5d`, `/kronos NVDA +6 -4` (race levels). Only the owner chat can use the bot.

## Local

```bash
python run.py NVDA --dry-run          # print instead of sending
KRONOS_DEVICE=mps python run.py NVDA --dry-run   # Apple GPU
pytest tests/
```

## Notes

- `model/` is vendored unmodified from shiyu-coder/Kronos @ 67b630e (MIT, see `LICENSE-KRONOS`). The weights are pinned to the revisions upstream's regression tests verify.
- `from_pretrained` leaves the model in training mode, so the wrapper calls `.eval()` (otherwise dropout stays on at inference).
- `predict()` averages its samples, so the wrapper uses `predict_batch` on N copies of the series to get N independent paths.
- Data: Yahoo daily, split- and dividend-adjusted, with explicit start/end dates. Today's unfinished bar is excluded before 16:15 ET. Forecast dates follow the NYSE holiday calendar.
