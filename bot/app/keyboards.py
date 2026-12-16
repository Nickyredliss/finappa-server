from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def adult_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="Мне 18+ — продолжить", callback_data="adult:yes")]]
    )


def menu_kb(broker_url: str = "") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(text="📊 Сигналы", callback_data="menu:signals"),
            InlineKeyboardButton(text="🎓 Курс", callback_data="menu:course"),
        ],
        [
            InlineKeyboardButton(text="📈 Статистика", callback_data="menu:stats"),
            InlineKeyboardButton(text="⚠️ Риск", callback_data="menu:risk"),
        ],
    ]
    if broker_url:
        rows.append([InlineKeyboardButton(text="💼 Открыть счёт у брокера", url=broker_url)])
    else:
        rows.append([InlineKeyboardButton(text="💼 Брокер", callback_data="menu:broker_missing")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def course_kb(lessons: list) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=lesson["title"], callback_data=f"lesson:{lesson['id']}")]
        for lesson in lessons
    ]
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def lesson_kb(lesson_id: int, total: int) -> InlineKeyboardMarkup:
    rows = []
    nav = []
    if lesson_id > 1:
        nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"lesson:{lesson_id - 1}"))
    if lesson_id < total:
        nav.append(InlineKeyboardButton(text="Далее ➡️", callback_data=f"lesson:{lesson_id + 1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(text="🎓 Все уроки", callback_data="menu:course")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def signals_kb(broker_url: str = "") -> InlineKeyboardMarkup:
    rows = []
    if broker_url:
        rows.append([InlineKeyboardButton(text="💼 Открыть счёт у брокера", url=broker_url)])
    rows.append([InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def close_kb(signal_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Плюс", callback_data=f"close:{signal_id}:win"),
                InlineKeyboardButton(text="❌ Минус", callback_data=f"close:{signal_id}:lose"),
            ]
        ]
    )


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ В меню", callback_data="menu:home")]]
    )
