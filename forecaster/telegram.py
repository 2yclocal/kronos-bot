"""Minimal Telegram sender. Raises on failure (no silent green runs)."""
import os

import requests

LIMIT = 4000  # Telegram max is 4096


def split_message(text: str, limit: int = LIMIT) -> list[str]:
    parts, cur = [], ""
    for block in text.split("\n\n"):
        cand = f"{cur}\n\n{block}" if cur else block
        if len(cand) <= limit:
            cur = cand
        else:
            if cur:
                parts.append(cur)
            cur = block[:limit]
    if cur:
        parts.append(cur)
    return parts


def send(text: str, chat_id: str | None = None, token: str | None = None) -> None:
    token = token or os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = chat_id or os.environ["TELEGRAM_CHAT_ID"]
    for part in split_message(text):
        r = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": part, "parse_mode": "HTML",
                  "disable_web_page_preview": True},
            timeout=20,
        )
        if r.status_code != 200 or not r.json().get("ok"):
            raise RuntimeError(f"Telegram send failed: HTTP {r.status_code} {r.text[:200]}")
