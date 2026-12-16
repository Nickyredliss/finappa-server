from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from ..config import Config, click_url
from ..db import Database
from ..keyboards import close_kb, signals_kb
from ..partners import format_partner_report, partner_link
from ..signals import format_signal, parse_signal_args, breakeven_winrate

router = Router()
logger = logging.getLogger(__name__)

FORMAT_HELP = (
    "Формат:\n<code>/signal EURUSD buy 12:35 1.0850 1.0845 отбой от поддержки</code>\n\n"
    "Пара · направление · экспирация · [вход] · [уровень] · [комментарий]"
)


def _is_admin(user_id: int, cfg: Config) -> bool:
    return user_id in cfg.admin_ids


@router.message(Command("signal"))
async def cmd_signal(
    message: Message, command: CommandObject, db: Database, cfg: Config, bot: Bot
) -> None:
    if not _is_admin(message.from_user.id, cfg):
        await message.answer("Команда только для админа.")
        return
    try:
        data = parse_signal_args(command.args or "")
    except ValueError as exc:
        await message.answer(f"{exc}\n\n{FORMAT_HELP}")
        return

    signal_id = db.add_signal(**data)
    signal = db.get_signal(signal_id)
    text = format_signal(signal, broker_name=cfg.broker_name)
    await message.answer(text, reply_markup=close_kb(signal_id))

    sent = 0
    for tg_id in db.active_user_ids():
        try:
            await bot.send_message(
                tg_id, text, reply_markup=signals_kb(click_url(cfg, tg_id, signal_id))
            )
            db.mark_delivered(signal_id, tg_id)
            sent += 1
        except TelegramForbiddenError:
            db.deactivate_user(tg_id)
        except TelegramRetryAfter as exc:
            await asyncio.sleep(exc.retry_after)
        except Exception:
            logger.exception("failed to deliver signal %s to %s", signal_id, tg_id)
        await asyncio.sleep(0.05)

    await message.answer(f"Сигнал #{signal_id} отправлен: {sent}.")


@router.message(Command("close"))
async def cmd_close(message: Message, command: CommandObject, db: Database, cfg: Config) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    parts = (command.args or "").split()
    if len(parts) != 2 or parts[1].lower() not in ("win", "lose", "void"):
        await message.answer("Формат: <code>/close 12 win</code> (win | lose | void)")
        return
    try:
        signal_id = int(parts[0])
    except ValueError:
        await message.answer("ID сигнала должен быть числом.")
        return
    ok = db.close_signal(signal_id, parts[1].lower())
    await message.answer("Записано." if ok else "Сигнал не найден или уже закрыт.")


@router.callback_query(F.data.startswith("close:"))
async def close_callback(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    if not _is_admin(callback.from_user.id, cfg):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    try:
        _, raw_id, result = callback.data.split(":")
        signal_id = int(raw_id)
    except (ValueError, AttributeError):
        await callback.answer("Некорректная кнопка.", show_alert=True)
        return
    ok = db.close_signal(signal_id, result)
    await callback.answer("Записано." if ok else "Уже закрыт.")
    if ok and callback.message:
        await callback.message.edit_reply_markup(reply_markup=None)


@router.message(Command("export"))
async def cmd_export(message: Message, db: Database, cfg: Config) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    data = db.export_signals_csv().encode("utf-8")
    document = BufferedInputFile(data, filename="signals.csv")
    await message.answer_document(document, caption="Все сигналы и результаты.")


@router.message(Command("adminstats"))
async def cmd_adminstats(message: Message, db: Database, cfg: Config) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    stats = db.stats(30)
    be = breakeven_winrate(cfg.payout_percent)
    lines = [
        "<b>Админ-сводка</b>",
        f"Пользователей: {len(db.active_user_ids())}",
        f"Кликов по ссылке: {db.clicks_count()}",
        f"Сигналов закрыто: {stats['total']} (плюс {stats['wins']}, минус {stats['losses']})",
        f"Винрейт: {stats['winrate']}% · безубыток: {be}%",
        "",
        "<b>События партнёрки</b>",
    ]
    events = db.event_counts()
    if events:
        lines.extend(f"{row['type']}: {row['total']}" for row in events)
    else:
        lines.append("пока нет")
    lines.append("")
    lines.append("<b>По парам</b>")
    pairs = db.stats_by_pair(30)
    if pairs:
        for row in pairs:
            rate = round(row["wins"] / row["total"] * 100, 1) if row["total"] else 0
            lines.append(f"{row['pair']}: {rate}% ({row['total']})")
    else:
        lines.append("пока нет")
    await message.answer("\n".join(lines))


@router.message(Command("partner_add"))
async def cmd_partner_add(
    message: Message, command: CommandObject, db: Database, cfg: Config
) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    parts = (command.args or "").split(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "Формат: <code>/partner_add 1 35 Канал Ивана</code>\n"
            "ID · доля партнёра в % · название"
        )
        return
    try:
        partner_id, split = int(parts[0]), int(parts[1])
    except ValueError:
        await message.answer("ID и доля должны быть числами.")
        return
    db.add_partner(partner_id, parts[2].strip(), max(0, min(90, split)))
    await message.answer(f"Партнёр #{partner_id} сохранён: {parts[2].strip()}, {split}%.")


@router.message(Command("partner_access"))
async def cmd_partner_access(
    message: Message, command: CommandObject, db: Database, cfg: Config
) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    parts = (command.args or "").split()
    if len(parts) != 2:
        await message.answer("Формат: <code>/partner_access 1 123456789</code>")
        return
    try:
        partner_id, tg_id = int(parts[0]), int(parts[1])
    except ValueError:
        await message.answer("Оба значения должны быть числами.")
        return
    ok = db.set_partner_tg(partner_id, tg_id)
    await message.answer("Доступ выдан." if ok else "Партнёр не найден.")


@router.message(Command("partner_link"))
async def cmd_partner_link(
    message: Message, command: CommandObject, db: Database, cfg: Config, bot: Bot
) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    try:
        partner_id = int((command.args or "").strip())
    except ValueError:
        await message.answer("Формат: <code>/partner_link 1</code>")
        return
    partner = db.get_partner(partner_id)
    if partner is None:
        await message.answer("Партнёр не найден.")
        return
    me = await bot.get_me()
    link = partner_link(me.username or "", partner_id)
    await message.answer(
        format_partner_report(partner, db.partner_stats(partner_id), link),
        disable_web_page_preview=True,
    )


@router.message(Command("partners"))
async def cmd_partners(message: Message, db: Database, cfg: Config) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    rows = db.partners()
    if not rows:
        await message.answer("Партнёров пока нет. /partner_add")
        return
    lines = ["<b>Партнёры</b>"]
    for partner in rows:
        stats = db.partner_stats(partner["id"])
        lines.append(
            f"#{partner['id']} {partner['name']} · {partner['split']}% · "
            f"юзеров {stats['users']} · FTD {stats['ftds']} · ${stats['deposits']:.0f}"
        )
    await message.answer("\n".join(lines))


@router.message(Command("partner_report"))
async def cmd_partner_report(
    message: Message, command: CommandObject, db: Database, cfg: Config, bot: Bot
) -> None:
    if not _is_admin(message.from_user.id, cfg):
        return
    try:
        partner_id = int((command.args or "").strip())
    except ValueError:
        await message.answer("Формат: <code>/partner_report 1</code>")
        return
    partner = db.get_partner(partner_id)
    if partner is None:
        await message.answer("Партнёр не найден.")
        return
    me = await bot.get_me()
    link = partner_link(me.username or "", partner_id)
    await message.answer(
        format_partner_report(partner, db.partner_stats(partner_id), link),
        disable_web_page_preview=True,
    )
