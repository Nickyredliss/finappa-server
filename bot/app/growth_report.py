from __future__ import annotations

import asyncio
import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
REPORT_HOUR = int(os.getenv("GROWTH_REPORT_HOUR", "10"))
SITE_STATS = os.getenv(
    "GROWTH_SITE_STATS",
    "https://bestbrokerbinaryoptions.com/api/stats?token=stats_09ffefd3aa0ece990661786e",
)
STATE_FILE = Path(os.getenv("GROWTH_STATE") or Path(__file__).with_name("growth_state.json"))
LAST_FILE = Path(os.getenv("GROWTH_REPORT_LAST") or "growth_report_date.txt")


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        logger.exception("growth_state read failed")
        return {}


def _site() -> dict:
    try:
        with urllib.request.urlopen(SITE_STATS, timeout=25) as r:
            d = json.load(r)
        return {"go": d.get("goTotal"), "views": d.get("totalViews")}
    except Exception as e:  # noqa: BLE001
        return {"err": str(e)[:80]}


def _users(db):
    try:
        with db._lock:  # noqa: SLF001
            return db._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]  # noqa: SLF001
    except Exception:
        return None


def _fmt_dt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d.%m %H:%M")
    except Exception:
        return iso or "—"


def build_text(db) -> str:
    st = _load_state()
    m = st.get("metrics", {}) or {}
    site = _site()
    users = _users(db)
    q = st.get("queue", []) or []
    nxt = q[0] if q else None

    lines = ["📊 Автопилот «Сигналы и статистика» — отчёт", ""]
    if st.get("pause_until"):
        lines.append(f"⏸ Пауза до {_fmt_dt(st['pause_until'])} МСК" + (f" ({st.get('pause_reason','')})" if st.get("pause_reason") else ""))
    else:
        lines.append("▶️ Паузы нет — гейт решает по лимитам")
    if nxt:
        lines.append(f"Следующий шаг: {nxt.get('platform')} · {nxt.get('id')} · {nxt.get('variable')}")
    lines.append(f"Последний замер: {_fmt_dt(st.get('last_measure', ''))}")
    lines.append("")
    lines.append("Цифры на момент замера:")
    lines.append(f"• YouTube: {m.get('youtube_shorts', '—')} Shorts · просмотры {m.get('youtube_views', '—')}")
    lines.append(f"• VK: {m.get('vk_clips', '—')} клипов · просмотры {m.get('vk_views', '—')}")
    lines.append(f"• Сайт сейчас: /go {site.get('go')} · страниц {site.get('views')}")
    if users is not None:
        lines.append(f"• Бот: {users} пользователей")
    lines.append(f"• FTD: {m.get('ftd', 0)} · сигналов за 30 дн: {m.get('signals_30d', 0)}")
    lines.append("")
    lines.append("⚠️ Свежие метрики YouTube/VK обновляются только с Mac.")
    return "\n".join(lines)


async def growth_report_loop(bot, db, cfg) -> None:
    if os.getenv("GROWTH_REPORT_ENABLED", "0") != "1":
        logger.info("growth report loop disabled (GROWTH_REPORT_ENABLED != 1)")
        return
    logger.info("growth report loop started: hour=%s MSK", REPORT_HOUR)
    while True:
        try:
            now = datetime.now(MSK)
            if now.hour >= REPORT_HOUR:
                today = now.date().isoformat()
                last = LAST_FILE.read_text().strip() if LAST_FILE.exists() else ""
                if last != today:
                    text = build_text(db)
                    for aid in cfg.admin_ids:
                        await bot.send_message(aid, text)
                    LAST_FILE.write_text(today)
                    logger.info("growth report sent to %s", cfg.admin_ids)
        except Exception:
            logger.exception("growth report error")
        await asyncio.sleep(300)
