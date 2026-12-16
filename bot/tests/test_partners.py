from __future__ import annotations

import pytest

from app.db import Database
from app.partners import parse_start_payload, partner_link


@pytest.mark.parametrize(
    "payload,expected",
    [
        ("p01_tgpost", (1, "tgpost")),
        ("p12", (12, "")),
        ("p7_yt", (7, "yt")),
        ("yt_shorts_01", (None, "yt_shorts_01")),
        ("", (None, "")),
    ],
)
def test_parse_start_payload(payload, expected):
    assert parse_start_payload(payload) == expected


def test_partner_link():
    assert partner_link("signals_bot", 1) == "https://t.me/signals_bot?start=p01"
    assert partner_link("signals_bot", 12, "yt") == "https://t.me/signals_bot?start=p12_yt"


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    database.init()
    return database


def test_partner_attribution_and_stats(db):
    db.add_partner(1, "Канал Ивана", split=35)
    db.upsert_user(10, "user", "tgpost", partner_id=1)
    db.log_click(10, "Quotex", "10:1")
    db.log_event(10, "reg")
    db.log_event(10, "ftd", "sum=50")

    stats = db.partner_stats(1)
    assert stats["users"] == 1
    assert stats["clicks"] == 1
    assert stats["regs"] == 1
    assert stats["ftds"] == 1
    assert stats["deposits"] == 50.0


def test_first_partner_wins(db):
    db.add_partner(1, "Первый")
    db.add_partner(2, "Второй")
    db.upsert_user(10, "user", "a", partner_id=1)
    db.upsert_user(10, "user2", "b", partner_id=2)
    user = db.get_user(10)
    assert user["partner_id"] == 1
    assert user["source"] == "a"


def test_partner_access(db):
    db.add_partner(1, "Канал")
    assert db.partner_by_tg(555) is None
    assert db.set_partner_tg(1, 555) is True
    partner = db.partner_by_tg(555)
    assert partner["id"] == 1
    assert db.set_partner_tg(99, 555) is False
