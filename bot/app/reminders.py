from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

from .config import Config
from .db import Database

logger = logging.getLogger(__name__)

NO_REGISTRATION = [
    ("r20", timedelta(minutes=20)),
    ("r50", timedelta(minutes=50)),
    ("d1", timedelta(days=1)),
    ("d3", timedelta(days=3)),
]

REGISTERED_NO_DEPOSIT = [
    ("reg_d1", timedelta(days=1)),
    ("reg_d3", timedelta(days=3)),
]


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def due_reminders(db: Database, now: datetime, limit: int = 50) -> list[tuple[int, str]]:
    due: list[tuple[int, str]] = []
    for row in db.user_activity():
        if not row["active"] or row["ftd_at"]:
            continue
        if row["reg_at"]:
            base = _parse(row["reg_at"])
            kinds = REGISTERED_NO_DEPOSIT
        else:
            base = _parse(row["created_at"])
            kinds = NO_REGISTRATION

        eligible = [
            (index, kind)
            for index, (kind, delta) in enumerate(kinds)
            if now - base >= delta and not db.reminder_sent(row["tg_id"], kind)
        ]
        if not eligible:
            continue

        index, kind = eligible[-1]
        for earlier_kind, _ in kinds[:index]:
            db.mark_reminder(row["tg_id"], earlier_kind)
        due.append((row["tg_id"], kind))
        if len(due) >= limit:
            break
    return due


def reminder_text(kind: str, cfg: Config, broker_url: str) -> str:
    promo = f"\nПромокод: <b>{cfg.broker_promo}</b> (+50% к депозиту от $10)." if cfg.broker_promo else ""
    broker = f"\n{broker_url}" if broker_url else ""
    texts = {
        "r20": "Ты зашёл в бот, но курс не открыл.\n\n7 уроков по 2 минуты — начни с первого: /course",
        "r50": (
            f"Если решишь торговать — вот брокер, которым пользуемся: <b>{cfg.broker_name}</b>."
            f"{promo}{broker}\n\n18+. Не гарантия дохода."
        ),
        "d1": (
            "Короткое напоминание: сигналы без статистики — это лотерея.\n\n"
            "В боте есть /stats: винрейт и точка безубытка. Посмотри до первого депозита."
        ),
        "d3": (
            "Если передумал — это нормально.\n\n"
            "Если хочешь разобраться — начни с /risk: правила важнее сигналов."
        ),
        "reg_d1": (
            "Регистрация есть, депозита нет. Это нормально.\n\n"
            f"Посмотри /risk и реши, готов ли терять эти деньги. Если да — первый депозит от $10.{promo}{broker}"
        ),
        "reg_d3": (
            "Не торопись. Бот бесплатный, сигналы и статистика никуда не денутся.\n\n"
            "Если решишь — /broker."
        ),
    }
    return texts[kind]


async def reminder_loop(bot: Bot, db: Database, cfg: Config, interval: int = 60) -> None:
    logger.info("reminder loop started, interval=%ss", interval)
    while True:
        try:
            now = datetime.now(timezone.utc)
            for tg_id, kind in due_reminders(db, now):
                try:
                    await bot.send_message(tg_id, reminder_text(kind, cfg, cfg.broker_url(tg_id)))
                    db.mark_reminder(tg_id, kind)
                except TelegramForbiddenError:
                    db.deactivate_user(tg_id)
                except TelegramRetryAfter as exc:
                    await asyncio.sleep(exc.retry_after)
                except Exception:
                    logger.exception("reminder %s to %s failed", kind, tg_id)
                await asyncio.sleep(0.05)
        except Exception:
            logger.exception("reminder loop iteration failed")
        await asyncio.sleep(interval)
