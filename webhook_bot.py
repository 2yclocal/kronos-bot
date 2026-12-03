#!/usr/bin/env python3
"""Telegram webhook bot for @Kronos_1D_bot — runs on Render free tier (no torch).

/kronos NVDA [AMD ...] [5d] [+6] [-4]  ->  dispatches GitHub Actions forecast.yml,
which runs the model and posts the result back to Telegram (~2–5 min).

Only TELEGRAM_CHAT_ID may use the bot: the repo is public and every request
spends runner time.

Environment (Render dashboard):
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    GITHUB_TOKEN        fine-grained PAT, Actions: Read & Write on this repo only
    GITHUB_REPOSITORY   e.g. 2yclocal/kronos-bot
"""
import html
import logging
import os
import sys
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests
from flask import Flask, abort, jsonify, request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forecaster import request as rq  # stdlib-only module

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("kronos_bot")

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
if not BOT_TOKEN:
    log.error("TELEGRAM_BOT_TOKEN not set")
    sys.exit(1)
OWNER_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"
_MT = ZoneInfo("America/Denver")

app = Flask(__name__)


def _send(chat_id, text: str):
    r = requests.post(f"{BASE}/sendMessage", json={
        "chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True,
    }, timeout=15)
    if r.status_code != 200:
        log.error(f"sendMessage failed {r.status_code}: {r.text[:200]}")


def _dispatch(req: rq.Request) -> tuple[bool, str]:
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token or not REPO:
        return False, "GITHUB_TOKEN / GITHUB_REPOSITORY not set on Render"
    text = " ".join(req.tickers) + f" {req.horizon}d +{req.up:g} -{req.down:g}"
    r = requests.post(
        f"https://api.github.com/repos/{REPO}/actions/workflows/forecast.yml/dispatches",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"},
        json={"ref": "main", "inputs": {"request": text}},
        timeout=10,
    )
    if r.status_code == 204:
        return True, text
    return False, f"GitHub HTTP {r.status_code}: {r.text[:120]}"


_HELP = (
    "<b>Kronos 1D forecast bot</b>\n\n"
    "<code>/kronos NVDA</code> — 10-day forecast\n"
    "<code>/kronos NVDA AMD 5d</code> — up to 5 tickers, 1–20 day horizon\n"
    "<code>/kronos NVDA +6 -4</code> — race levels (default +5 / −3)\n\n"
    "Runs on GitHub Actions; the reply takes ~2–5 min.\n"
    "⚠️ Kronos is UNVALIDATED for US swing trades — output is model opinion, not a signal."
)


def _handle(msg: dict):
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if not text.startswith("/"):
        return
    if OWNER_CHAT and str(chat_id) != OWNER_CHAT:
        log.warning(f"ignored chat {chat_id}")
        _send(chat_id, "This bot is private.")
        return

    cmd = text.split()[0].split("@")[0].lower()
    if cmd in ("/start", "/help"):
        _send(chat_id, _HELP)
        return
    if cmd not in ("/kronos", "/k", "/forecast"):
        _send(chat_id, "Unknown command — try /help")
        return

    try:
        req = rq.parse(text)
    except rq.RequestError as e:
        _send(chat_id, f"⚠️ {html.escape(str(e))}")
        return
    ok, info = _dispatch(req)
    now = datetime.now(timezone.utc).astimezone(_MT).strftime("%-I:%M %p %Z")
    if ok:
        _send(chat_id, f"⏳ Forecasting <b>{html.escape(', '.join(req.tickers))}</b> "
                       f"({req.horizon}d, +{req.up:g}% / −{req.down:g}%) — queued {now}, "
                       f"reply in ~2–5 min")
    else:
        _send(chat_id, f"⚠️ Couldn't start the forecast: {html.escape(info)}")


@app.route(f"/webhook/{BOT_TOKEN}", methods=["POST"])
def webhook():
    update = request.get_json(silent=True)
    if not update:
        abort(400)

    def _process():
        try:
            msg = update.get("message") or update.get("channel_post")
            if msg:
                _handle(msg)
        except Exception as exc:
            log.error(f"handler error: {exc}")

    threading.Thread(target=_process, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/health")
def health():
    return "ok", 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
