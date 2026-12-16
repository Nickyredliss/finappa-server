from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..config import Config
from ..db import Database
from ..keyboards import back_kb
from ..partners import format_partner_report
from ..signals import format_stats

router = Router()


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, cfg: Config) -> None:
    await message.answer(format_stats(db.stats(30), cfg.payout_percent), reply_markup=back_kb())


@router.callback_query(F.data == "menu:stats")
async def menu_stats(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            format_stats(db.stats(30), cfg.payout_percent), reply_markup=back_kb()
        )


@router.message(Command("mystats"))
async def cmd_mystats(message: Message, db: Database) -> None:
    partner = db.partner_by_tg(message.from_user.id)
    if partner is None:
        await message.answer("Команда для партнёров. Если ты партнёр — попроси админа выдать доступ.")
        return
    await message.answer(
        format_partner_report(partner, db.partner_stats(partner["id"])),
        disable_web_page_preview=True,
    )
