from __future__ import annotations

import pytest

from app.signals import breakeven_winrate, format_signal, format_stats, parse_signal_args


def test_parse_full_signal():
    data = parse_signal_args("EURUSD buy 12:35 1.0850 1.0845 отбой от поддержки")
    assert data == {
        "pair": "EURUSD",
        "direction": "BUY",
        "expiry": "12:35",
        "entry": 1.085,
        "level": 1.0845,
        "comment": "отбой от поддержки",
    }


def test_parse_minimal_signal():
    data = parse_signal_args("GBPUSD sell 13:10")
    assert data["pair"] == "GBPUSD"
    assert data["direction"] == "SELL"
    assert data["entry"] is None
    assert data["level"] is None
    assert data["comment"] == ""


def test_parse_up_down_aliases():
    assert parse_signal_args("EURUSD up 10:00")["direction"] == "BUY"
    assert parse_signal_args("EURUSD down 10:00")["direction"] == "SELL"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "EURUSD",
        "EURUSD hold 12:35",
        "EURUSD buy 1235",
        "EU buy 12:35",
    ],
)
def test_parse_rejects_bad_input(raw):
    with pytest.raises(ValueError):
        parse_signal_args(raw)


def test_breakeven():
    assert breakeven_winrate(80) == 55.6
    assert breakeven_winrate(70) == 58.8
    assert breakeven_winrate(100) == 50.0


def test_format_signal_escapes_html():
    signal = {
        "id": 7,
        "pair": "EURUSD",
        "direction": "BUY",
        "expiry": "12:35",
        "entry": 1.085,
        "level": 1.0845,
        "comment": "<script>alert(1)</script>",
        "result": None,
    }
    text = format_signal(signal, broker_name="Quotex")
    assert "&lt;script&gt;" in text
    assert "<script>" not in text
    assert "#7" in text


def test_format_stats_verdict():
    stats = {"total": 100, "wins": 60, "losses": 40, "winrate": 60.0, "days": 30}
    text = format_stats(stats, 80)
    assert "60.0%" in text
    assert "55.6%" in text
    assert "выше безубытка" in text
