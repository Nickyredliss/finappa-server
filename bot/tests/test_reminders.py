from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.config import Config
from app.db import Database
from app.reminders import due_reminders, reminder_text


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "reminders.db"))
    database.init()
    return database


def set_created(db, tg_id, value):
    with db._conn:
        db._conn.execute(
            "UPDATE users SET created_at = ? WHERE tg_id = ?",
            (value.isoformat(timespec="seconds"), tg_id),
        )


def set_event(db, tg_id, event_type, value):
    with db._conn:
        db._conn.execute(
            "UPDATE events SET created_at = ? WHERE tg_id = ? AND type = ?",
            (value.isoformat(timespec="seconds"), tg_id, event_type),
        )


NOW = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_no_registration_sequence(db):
    db.upsert_user(1, "user")
    set_created(db, 1, NOW - timedelta(minutes=25))
    assert due_reminders(db, NOW) == [(1, "r20")]

    db.mark_reminder(1, "r20")
    set_created(db, 1, NOW - timedelta(minutes=55))
    assert due_reminders(db, NOW) == [(1, "r50")]


def test_old_user_gets_latest_only(db):
    db.upsert_user(2, "old")
    set_created(db, 2, NOW - timedelta(days=4))
    assert due_reminders(db, NOW) == [(2, "d3")]


def test_registered_no_deposit(db):
    db.upsert_user(3, "reg")
    set_created(db, 3, NOW - timedelta(days=5))
    db.log_event(3, "reg")
    set_event(db, 3, "reg", NOW - timedelta(days=2))
    assert due_reminders(db, NOW) == [(3, "reg_d1")]


def test_deposited_user_skipped(db):
    db.upsert_user(4, "dep")
    set_created(db, 4, NOW - timedelta(days=10))
    db.log_event(4, "reg")
    db.log_event(4, "ftd")
    assert due_reminders(db, NOW) == []


def test_inactive_user_skipped(db):
    db.upsert_user(5, "ban")
    db.deactivate_user(5)
    set_created(db, 5, NOW - timedelta(days=10))
    assert due_reminders(db, NOW) == []


def test_reminder_text_has_promo():
    cfg = Config(
        bot_token="t",
        admin_ids=(),
        db_path=":memory:",
        broker_name="Pocket Option",
        broker_link="https://example.com",
        postback_secret="s",
        postback_port=8080,
        public_base_url="",
        payout_percent=80,
        admin_channel_id=0,
        broker_promo="WELCOME50",
        append_subid=False,
    )
    text = reminder_text("r50", cfg, "https://example.com")
    assert "WELCOME50" in text
    assert "Pocket Option" in text
    assert "https://example.com" in text
