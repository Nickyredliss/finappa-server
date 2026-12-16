from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Config
from app.db import Database
from app.web import create_app


def make_config(**overrides) -> Config:
    values = {
        "bot_token": "test",
        "admin_ids": (),
        "db_path": ":memory:",
        "broker_name": "Quotex",
        "broker_link": "https://quotex.example/?ref=1&sub1={subid}",
        "postback_secret": "s3cret",
        "postback_port": 8080,
        "public_base_url": "",
        "payout_percent": 80,
        "admin_channel_id": 0,
        "broker_promo": "",
        "append_subid": False,
    }
    values.update(overrides)
    return Config(**values)


def make_client(tmp_path, **overrides):
    db = Database(str(tmp_path / "test.db"))
    db.init()
    client = TestClient(create_app(db, make_config(**overrides)))
    return client, db


def test_health(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/health").json() == {"ok": True}


def test_go_logs_click_and_redirects(tmp_path):
    client, db = make_client(tmp_path)
    response = client.get("/go/42?signal=7", follow_redirects=False)
    assert response.status_code == 302
    assert "sub1=42" in response.headers["location"]
    assert db.clicks_count() == 1


def test_go_without_broker_link(tmp_path):
    client, _ = make_client(tmp_path, broker_link="")
    assert client.get("/go/42").status_code == 404


def test_postback_requires_secret(tmp_path):
    client, db = make_client(tmp_path)
    assert client.get("/postback", params={"sub1": "42"}).status_code == 403
    assert db.event_counts() == []


def test_postback_logs_event(tmp_path):
    client, db = make_client(tmp_path)
    response = client.get(
        "/postback", params={"secret": "s3cret", "sub1": "42", "event": "ftd", "sum": "50"}
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    counts = {row["type"]: row["total"] for row in db.event_counts()}
    assert counts == {"ftd": 1}
