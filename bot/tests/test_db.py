from __future__ import annotations

import pytest

from app.db import Database


@pytest.fixture()
def db(tmp_path):
    database = Database(str(tmp_path / "test.db"))
    database.init()
    return database


def test_first_source_wins(db):
    db.upsert_user(1, "nick", "src_a")
    assert db.get_user(1)["source"] == "src_a"

    db.upsert_user(1, "nick2", "src_b")
    user = db.get_user(1)
    assert user["source"] == "src_a"
    assert user["username"] == "nick2"


def test_adult_gate(db):
    db.upsert_user(1, "nick")
    assert db.is_adult(1) is False
    db.set_adult(1)
    assert db.is_adult(1) is True


def test_signal_lifecycle_and_stats(db):
    win_id = db.add_signal("EURUSD", "BUY", "12:35", 1.0850, 1.0845, "отбой")
    lose_id = db.add_signal("GBPUSD", "SELL", "13:10", 1.2710, 1.2720, "сопротивление")

    assert db.close_signal(win_id, "win") is True
    assert db.close_signal(lose_id, "lose") is True
    assert db.close_signal(lose_id, "win") is False  # повторно закрыть нельзя

    stats = db.stats(30)
    assert stats["total"] == 2
    assert stats["wins"] == 1
    assert stats["losses"] == 1
    assert stats["winrate"] == 50.0


def test_export_csv(db):
    sid = db.add_signal("EURUSD", "BUY", "12:35", 1.0850, 1.0845, "тест, запятая")
    db.close_signal(sid, "win")
    csv_text = db.export_signals_csv()
    assert "EURUSD" in csv_text
    assert "win" in csv_text


def test_tracking(db):
    db.log_click(1, "Quotex", "1:5")
    db.log_event(1, "reg", "sum=0")
    db.log_event(1, "ftd", "sum=50")

    assert db.clicks_count() == 1
    counts = {row["type"]: row["total"] for row in db.event_counts()}
    assert counts == {"ftd": 1, "reg": 1}


def test_lessons_seed_and_read(db):
    db.seed_lessons([{"id": 1, "title": "Урок", "body": "Текст"}])
    db.seed_lessons([{"id": 1, "title": "Урок 1", "body": "Новый текст"}])
    lesson = db.lesson(1)
    assert lesson["title"] == "Урок 1"
    assert len(db.lessons()) == 1
