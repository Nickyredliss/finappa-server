from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message

from ..config import Config, click_url
from ..db import Database
from ..keyboards import adult_kb, back_kb, menu_kb
from ..partners import parse_start_payload
from ..texts import ADULT_TEXT, MENU_TEXT, RISK_TEXT, START_TEXT

router = Router()


async def send_menu(message: Message, db: Database, cfg: Config) -> None:
    db.set_stage(message.from_user.id, "menu")
    await message.answer(MENU_TEXT, reply_markup=menu_kb(click_url(cfg, message.from_user.id)))


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, db: Database, cfg: Config) -> None:
    partner_id, source = parse_start_payload(command.args or "")
    db.upsert_user(message.from_user.id, message.from_user.username, source, partner_id)
    if not db.is_adult(message.from_user.id):
        await message.answer(START_TEXT)
        await message.answer(ADULT_TEXT, reply_markup=adult_kb())
        return
    await send_menu(message, db, cfg)


@router.callback_query(F.data == "adult:yes")
async def adult_yes(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    db.set_adult(callback.from_user.id)
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(MENU_TEXT, reply_markup=menu_kb(click_url(cfg, callback.from_user.id)))


@router.callback_query(F.data == "menu:home")
async def menu_home(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    db.set_stage(callback.from_user.id, "menu")
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(MENU_TEXT, reply_markup=menu_kb(click_url(cfg, callback.from_user.id)))


@router.callback_query(F.data == "menu:risk")
async def menu_risk(callback: CallbackQuery) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(RISK_TEXT, reply_markup=back_kb())


@router.callback_query(F.data == "menu:broker_missing")
async def broker_missing(callback: CallbackQuery) -> None:
    await callback.answer(
        "Ссылка на брокера ещё не настроена. Появится после подключения партнёрки.",
        show_alert=True,
    )
