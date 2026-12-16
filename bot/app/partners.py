from __future__ import annotations

import re

PARTNER_RE = re.compile(r"^p(\d{1,4})(?:_(.{1,48}))?$")


def parse_start_payload(payload: str) -> tuple[int | None, str]:
    """p01_tgpost -> (1, 'tgpost'); yt_shorts_01 -> (None, 'yt_shorts_01')."""
    payload = (payload or "").strip()
    if not payload:
        return None, ""
    match = PARTNER_RE.match(payload)
    if match:
        return int(match.group(1)), (match.group(2) or "")
    return None, payload[:64]


def partner_link(bot_username: str, partner_id: int, creative: str = "") -> str:
    suffix = f"_{creative}" if creative else ""
    return f"https://t.me/{bot_username}?start=p{partner_id:02d}{suffix}"


def format_partner_report(partner, stats: dict, link: str = "") -> str:
    lines = [
        f"🤝 <b>Партнёр #{partner['id']} — {partner['name']}</b>",
        f"Доля партнёра: {partner['split']}%",
        f"Период: {stats['days']} дн.",
        "",
        f"Пользователей: <b>{stats['users']}</b>",
        f"Кликов по брокеру: <b>{stats['clicks']}</b>",
        f"Регистраций: <b>{stats['regs']}</b>",
        f"Депозитов: <b>{stats['ftds']}</b>",
        f"Сумма депозитов: <b>${stats['deposits']:.2f}</b>",
        "",
        "Комиссия считается по данным кабинета брокера: RevShare берётся от его прибыли, а не от суммы депозита.",
    ]
    if link:
        lines.extend(["", f"Ссылка: {link}", "Метка уходит в брокера как subid."])
    return "\n".join(lines)
