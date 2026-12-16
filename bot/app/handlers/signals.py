from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..config import Config, click_url
from ..db import Database
from ..keyboards import signals_kb
from ..signals import format_history

router = Router()
HISTORY_TEXT = "📜 <b>Последние сигналы</b>\n\nПока сигналов нет. Они появятся после проверки стратегии на демо."


async def send_signals(message: Message, db: Database, cfg: Config) -> None:
    signals = db.recent_signals(10)
    text = format_history(signals) if signals else HISTORY_TEXT
    await message.answer(text, reply_markup=signals_kb(click_url(cfg, message.from_user.id)))


@router.message(Command("signals"))
async def cmd_signals(message: Message, db: Database, cfg: Config) -> None:
    await send_signals(message, db, cfg)


@router.callback_query(F.data == "menu:signals")
async def menu_signals(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    await callback.answer()
    if callback.message:
        signals = db.recent_signals(10)
        text = format_history(signals) if signals else HISTORY_TEXT
        await callback.message.edit_text(
            text, reply_markup=signals_kb(click_url(cfg, callback.from_user.id))
        )


@router.message(Command("broker"))
async def cmd_broker(message: Message, cfg: Config) -> None:
    url = click_url(cfg, message.from_user.id)
    if not url:
        await message.answer("Ссылка на брокера ещё не настроена.")
        return
    promo = (
        f"Промокод: <b>{cfg.broker_promo}</b> (+50% к депозиту от $10).\n\n"
        if cfg.broker_promo
        else ""
    )
    text = (
        f"💼 <b>{cfg.broker_name}</b>\n\n"
        "Ссылка партнёрская: если зарегистрируешься по ней, мы получим комиссию. "
        "На твои условия торговли это не влияет.\n\n"
        + promo
        + "⚠️ Не гарантия дохода. Риск потери депозита."
    )
    await message.answer(text, reply_markup=signals_kb(url))
