from __future__ import annotations

import asyncio
import logging

import uvicorn
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from .config import load_config
from .db import Database
from .handlers import admin, common, course, signals, stats
from .reminders import reminder_loop
from .auto_signals import auto_signal_loop
from .growth_report import growth_report_loop
from .texts import COURSE_LESSONS
from .web import create_app

logger = logging.getLogger(__name__)


def make_notifier(bot: Bot, admin_channel_id: int):
    async def notify(tg_id, event_type: str, amount: float) -> None:
        if not admin_channel_id:
            return
        text = f"🔔 {event_type}: tg_id={tg_id}, сумма={amount:g}"
        try:
            await bot.send_message(admin_channel_id, text)
        except Exception:
            logger.exception("failed to notify admin channel")

    return notify


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    if not cfg.bot_token:
        raise SystemExit("BOT_TOKEN не задан. Скопируй .env.example в .env и заполни.")

    db = Database(cfg.db_path)
    db.init()
    db.seed_lessons(COURSE_LESSONS)

    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(db=db, cfg=cfg)

    dp.include_router(admin.router)
    dp.include_router(common.router)
    dp.include_router(course.router)
    dp.include_router(signals.router)
    dp.include_router(stats.router)

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Начать"),
            BotCommand(command="signals", description="Последние сигналы"),
            BotCommand(command="stats", description="Статистика"),
            BotCommand(command="course", description="Курс"),
            BotCommand(command="broker", description="Брокер"),
        ]
    )

    app = create_app(db, cfg, notifier=make_notifier(bot, cfg.admin_channel_id))
    server = uvicorn.Server(
        uvicorn.Config(app, host="0.0.0.0", port=cfg.postback_port, log_level="info")
    )
    logger.info("postback server on :%s, bot polling started", cfg.postback_port)
    await asyncio.gather(
        dp.start_polling(bot),
        server.serve(),
        reminder_loop(bot, db, cfg),
        auto_signal_loop(bot, db, cfg),
        growth_report_loop(bot, db, cfg),
    )


if __name__ == "__main__":
    asyncio.run(main())
