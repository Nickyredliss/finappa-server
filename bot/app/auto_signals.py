"""Automatic signals: RSI 1h < 25 and RSI 4h < 30 -> BUY (mean reversion), expiry 3h.

Honest rule, no promises. Publishes to admins, settles results from Binance candles.
"""
from __future__ import annotations

import asyncio
import json
import logging
import urllib.request
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

PAIRS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
    "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "LTCUSDT",
]
EXPIRY_HOURS = 3
CHECK_EVERY = 300
RSI_1H_MAX = 25
RSI_4H_MAX = 30
COOLDOWN_HOURS = 12
RULE_TEXT = "RSI 1h<25 + RSI 4h<30"


def _f(x) -> float:
    return float(x)


BINANCE_HOSTS = ["https://api.binance.us", "https://api.binance.com"]


def fetch_klines(symbol: str, interval: str, limit: int = 120) -> list:
    last = None
    for host in BINANCE_HOSTS:
        url = f"{host}/api/v3/klines?symbol={symbol}&interval={interval}&limit={limit}"
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return json.load(r)
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise last


def rsi(closes: list[float], period: int = 14) -> list[float]:
    out = [50.0] * len(closes)
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    if len(gains) < period:
        return out
    ag = sum(gains[:period]) / period
    al = sum(losses[:period]) / period
    out[period] = 100 - 100 / (1 + (ag / al if al else 999))
    for i in range(period + 1, len(closes)):
        g, l = gains[i - 1], losses[i - 1]
        ag = (ag * (period - 1) + g) / period
        al = (al * (period - 1) + l) / period
        out[i] = 100 - 100 / (1 + (ag / al if al else 999))
    return out


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


async def _notify(bot, cfg, text: str) -> None:
    targets = []
    if getattr(cfg, "admin_channel_id", 0):
        targets.append(cfg.admin_channel_id)
    targets.extend(getattr(cfg, "admin_ids", ()) or ())
    for chat_id in targets:
        try:
            await bot.send_message(chat_id, text)
        except Exception:
            logger.exception("notify failed for %s", chat_id)


def _recent_same_pair(db, pair: str, now: datetime) -> bool:
    for s in db.recent_signals(60):
        if s["pair"] != pair:
            continue
        try:
            t = _parse(s["created_at"])
        except Exception:
            continue
        if now - t < timedelta(hours=COOLDOWN_HOURS):
            return True
    return False


async def check_signals(bot, db, cfg) -> None:
    now = datetime.now(timezone.utc)
    for pair in PAIRS:
        try:
            h1 = fetch_klines(pair, "1h", 120)
            h4 = fetch_klines(pair, "4h", 120)
        except Exception:
            logger.exception("klines failed for %s", pair)
            continue
        if len(h1) < 40 or len(h4) < 40:
            continue
        # only closed candles
        closes1 = [_f(r[4]) for r in h1[:-1]]
        closes4 = [_f(r[4]) for r in h4[:-1]]
        r1 = rsi(closes1)[-1]
        r4 = rsi(closes4)[-1]
        if r1 >= RSI_1H_MAX or r4 >= RSI_4H_MAX:
            continue
        if _recent_same_pair(db, pair, now):
            continue
        last = h1[-2]
        entry = _f(last[4])
        close_time = datetime.fromtimestamp(int(last[6]) / 1000, tz=timezone.utc)
        sid = db.add_signal(pair, "BUY", f"{EXPIRY_HOURS}ч", entry, None, RULE_TEXT)
        try:
            with db._lock, db._conn:  # type: ignore[attr-defined]
                db._conn.execute(
                    "UPDATE signals SET created_at = ? WHERE id = ?",
                    (_iso(close_time), sid),
                )
        except Exception:
            logger.exception("created_at update failed")
        until = close_time + timedelta(hours=EXPIRY_HOURS)
        text = (
            f"📊 <b>Сигнал #{sid}</b>\n"
            f"{pair} · BUY (вверх)\n"
            f"Вход: {entry:g}\n"
            f"Экспирация: {EXPIRY_HOURS}ч — до {until.strftime('%H:%M')} UTC\n"
            f"Правило: {RULE_TEXT}\n\n"
            f"18+ · не гарантия дохода, риск потери депозита"
        )
        await _notify(bot, cfg, text)
        logger.info("signal %s %s entry=%s rsi1h=%.1f rsi4h=%.1f", sid, pair, entry, r1, r4)


async def settle_signals(bot, db, cfg) -> None:
    now = datetime.now(timezone.utc)
    for s in db.recent_signals(60):
        if s["result"] is not None:
            continue
        try:
            t = _parse(s["created_at"])
        except Exception:
            continue
        expiry = t + timedelta(hours=EXPIRY_HOURS)
        if now < expiry:
            continue
        pair = s["pair"]
        try:
            rows = fetch_klines(pair, "1h", 200)
        except Exception:
            logger.exception("settle klines failed for %s", pair)
            continue
        want_open = int((expiry - timedelta(hours=1)).timestamp() * 1000)
        exit_close = None
        for r in rows:
            if int(r[0]) == want_open:
                exit_close = _f(r[4])
                break
        if exit_close is None:
            # fallback: last closed candle if expiry passed long ago
            exit_close = _f(rows[-2][4]) if len(rows) > 1 else None
        if exit_close is None or s["entry"] is None:
            continue
        win = exit_close > _f(s["entry"])
        db.close_signal(int(s["id"]), "win" if win else "lose")
        mark = "✅ плюс" if win else "❌ минус"
        text = (
            f"{mark} · сигнал #{s['id']} {pair}\n"
            f"{_f(s['entry']):g} → {exit_close:g}\n"
            f"Правило: {RULE_TEXT}"
        )
        await _notify(bot, cfg, text)
        logger.info("settled %s %s win=%s", s["id"], pair, win)


async def auto_signal_loop(bot, db, cfg) -> None:
    logger.info("auto signal loop started: %s", RULE_TEXT)
    while True:
        try:
            await check_signals(bot, db, cfg)
            await settle_signals(bot, db, cfg)
        except Exception:
            logger.exception("auto signal loop error")
        await asyncio.sleep(CHECK_EVERY)
