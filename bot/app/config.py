from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _ids(raw: str) -> tuple[int, ...]:
    return tuple(int(part) for part in raw.replace(" ", "").split(",") if part)


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: tuple[int, ...]
    db_path: str
    broker_name: str
    broker_link: str
    postback_secret: str
    postback_port: int
    public_base_url: str
    payout_percent: int
    admin_channel_id: int
    broker_promo: str
    append_subid: bool

    def broker_url(self, subid: int | str) -> str:
        if not self.broker_link:
            return ""
        if "{subid}" in self.broker_link:
            return self.broker_link.replace("{subid}", str(subid))
        if not self.append_subid:
            return self.broker_link
        sep = "&" if "?" in self.broker_link else "?"
        return f"{self.broker_link}{sep}sub1={subid}"


def load_config() -> Config:
    return Config(
        bot_token=os.getenv("BOT_TOKEN", ""),
        admin_ids=_ids(os.getenv("ADMIN_IDS", "")),
        db_path=os.getenv("DB_PATH", "bot.db"),
        broker_name=os.getenv("BROKER_NAME", "Quotex"),
        broker_link=os.getenv("BROKER_LINK", ""),
        postback_secret=os.getenv("POSTBACK_SECRET", "change-me-please"),
        postback_port=int(os.getenv("POSTBACK_PORT", "8080")),
        public_base_url=os.getenv("PUBLIC_BASE_URL", "").rstrip("/"),
        payout_percent=int(os.getenv("PAYOUT_PERCENT", "80")),
        admin_channel_id=int(os.getenv("ADMIN_CHANNEL_ID", "0")),
        broker_promo=os.getenv("BROKER_PROMO", ""),
        append_subid=os.getenv("APPEND_SUBID", "false").lower() == "true",
    )


def click_url(cfg: Config, tg_id: int, signal_id: int = 0) -> str:
    """Ссылка, которая сначала логирует клик на нашем сервере, потом ведёт к брокеру."""
    if cfg.public_base_url:
        return f"{cfg.public_base_url}/go/{tg_id}?signal={signal_id}"
    return cfg.broker_url(tg_id)
