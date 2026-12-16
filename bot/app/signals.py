from __future__ import annotations

import html
import re
from typing import Any, Optional

DIRECTION_MAP = {
    "buy": "BUY",
    "up": "BUY",
    "call": "BUY",
    "sell": "SELL",
    "down": "SELL",
    "put": "SELL",
}

PAIR_RE = re.compile(r"^[A-Za-z0-9]{5,12}$")
RESULT_LABELS = {"win": "✅ плюс", "lose": "❌ минус", "void": "➖ возврат"}


def parse_signal_args(text: str) -> dict[str, Any]:
    """Разбирает строку вида: EURUSD buy 12:35 1.0850 1.0845 комментарий."""
    parts = text.split()
    if len(parts) < 3:
        raise ValueError(
            "Формат: /signal ПАРА НАПРАВЛЕНИЕ ЭКСПИРАЦИЯ [ВХОД] [УРОВЕНЬ] [КОММЕНТАРИЙ]"
        )
    pair, direction, expiry = parts[0], parts[1].lower(), parts[2]
    if not PAIR_RE.match(pair):
        raise ValueError("Пара должна быть тикером, например EURUSD")
    if direction not in DIRECTION_MAP:
        raise ValueError("Направление: buy/sell (или up/down)")
    if ":" not in expiry or len(expiry) > 5:
        raise ValueError("Экспирация в формате ЧЧ:ММ, например 12:35")

    entry: Optional[float] = None
    level: Optional[float] = None
    comment_parts = parts[3:]

    if comment_parts:
        try:
            entry = float(comment_parts[0].replace(",", "."))
            comment_parts = comment_parts[1:]
        except ValueError:
            pass
    if comment_parts:
        try:
            level = float(comment_parts[0].replace(",", "."))
            comment_parts = comment_parts[1:]
        except ValueError:
            pass

    return {
        "pair": pair.upper(),
        "direction": DIRECTION_MAP[direction],
        "expiry": expiry,
        "entry": entry,
        "level": level,
        "comment": " ".join(comment_parts).strip(),
    }


def breakeven_winrate(payout_percent: float) -> float:
    """Винрейт, при котором стратегия не теряет деньги при данной выплате."""
    if payout_percent <= 0:
        return 100.0
    return round(100 / (1 + payout_percent / 100), 1)


def format_signal(signal: Any, broker_url: str = "", broker_name: str = "") -> str:
    result = signal["result"]
    head = f"📊 <b>Сигнал #{signal['id']}</b>"
    lines = [
        head,
        f"Пара: <b>{html.escape(str(signal['pair']))}</b>",
        f"Направление: <b>{signal['direction']}</b>",
        f"Экспирация: <b>{html.escape(str(signal['expiry']))}</b>",
    ]
    if signal["entry"] is not None:
        lines.append(f"Вход: <code>{signal['entry']}</code>")
    if signal["level"] is not None:
        lines.append(f"Уровень: <code>{signal['level']}</code>")
    if signal["comment"]:
        lines.append(f"Причина: {html.escape(str(signal['comment']))}")
    if result:
        lines.append(f"Результат: {RESULT_LABELS.get(result, result)}")
    else:
        lines.append("Результат: ⏳ ещё не закрыт")
    if broker_name:
        lines.append(f"\nБрокер: {html.escape(broker_name)} — ссылка партнёрская.")
    lines.append("⚠️ Не гарантия. Риск на сделку 1–2% депозита, торгуй только на те деньги, которые готов потерять.")
    return "\n".join(lines)


def format_history(signals: list[Any]) -> str:
    if not signals:
        return "Сигналов пока нет. Первые появятся после проверки стратегии на демо."
    lines = ["📜 <b>Последние сигналы</b>", ""]
    for sig in signals:
        mark = {"win": "✅", "lose": "❌", "void": "➖"}.get(sig["result"], "⏳")
        entry = f" @ {sig['entry']}" if sig["entry"] is not None else ""
        lines.append(f"{mark} #{sig['id']} {sig['pair']} {sig['direction']}{entry} · {sig['expiry']}")
    lines.append("")
    lines.append("Полная статистика — /stats")
    return "\n".join(lines)


def format_stats(stats: dict[str, Any], payout_percent: float) -> str:
    be = breakeven_winrate(payout_percent)
    verdict = "данных мало" if stats["total"] < 20 else (
        "выше безубытка" if stats["winrate"] >= be else "ниже безубытка"
    )
    return (
        "📈 <b>Статистика</b>\n"
        f"Период: {stats['days']} дн.\n"
        f"Закрытых сигналов: <b>{stats['total']}</b>\n"
        f"Плюсов: {stats['wins']} · Минусов: {stats['losses']}\n"
        f"Винрейт: <b>{stats['winrate']}%</b>\n"
        f"Точка безубытка при выплате {payout_percent:g}%: <b>{be}%</b>\n"
        f"Вывод: {verdict}.\n\n"
        "Убыточные сигналы не удаляются — иначе статистике нельзя верить."
    )
