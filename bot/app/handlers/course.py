from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from ..config import Config
from ..db import Database
from ..keyboards import course_kb, lesson_kb
from ..texts import COURSE_LESSONS

router = Router()


@router.message(Command("course"))
async def cmd_course(message: Message, db: Database) -> None:
    lessons = db.lessons()
    await message.answer(
        "<b>Курс: 7 уроков</b>\n\nКоротко и без воды. Начни с первого — дальше по порядку.",
        reply_markup=course_kb(lessons),
    )


@router.callback_query(F.data == "menu:course")
async def menu_course(callback: CallbackQuery, db: Database) -> None:
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            "<b>Курс: 7 уроков</b>\n\nКоротко и без воды. Начни с первого — дальше по порядку.",
            reply_markup=course_kb(db.lessons()),
        )


@router.callback_query(F.data.startswith("lesson:"))
async def show_lesson(callback: CallbackQuery, db: Database, cfg: Config) -> None:
    try:
        lesson_id = int(callback.data.split(":", 1)[1])
    except (IndexError, ValueError):
        await callback.answer("Некорректный урок", show_alert=True)
        return
    lesson = db.lesson(lesson_id)
    if lesson is None:
        await callback.answer("Урок не найден", show_alert=True)
        return
    db.set_stage(callback.from_user.id, f"lesson:{lesson_id}")
    await callback.answer()
    if callback.message:
        await callback.message.edit_text(
            lesson["body"],
            reply_markup=lesson_kb(lesson_id, len(COURSE_LESSONS)),
        )
