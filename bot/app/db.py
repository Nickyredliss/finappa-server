from __future__ import annotations

import csv
import io
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id       INTEGER PRIMARY KEY,
    username    TEXT,
    source      TEXT,
    partner_id  INTEGER,
    lang        TEXT DEFAULT 'ru',
    stage       TEXT DEFAULT 'new',
    is_adult    INTEGER DEFAULT 0,
    active      INTEGER DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS signals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    pair        TEXT NOT NULL,
    direction   TEXT NOT NULL,
    expiry      TEXT NOT NULL,
    entry       REAL,
    level       REAL,
    comment     TEXT,
    result      TEXT,
    created_at  TEXT NOT NULL,
    closed_at   TEXT
);

CREATE TABLE IF NOT EXISTS deliveries (
    signal_id   INTEGER NOT NULL,
    tg_id       INTEGER NOT NULL,
    sent_at     TEXT NOT NULL,
    PRIMARY KEY (signal_id, tg_id)
);

CREATE TABLE IF NOT EXISTS clicks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER NOT NULL,
    broker      TEXT NOT NULL,
    subid       TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id       INTEGER,
    type        TEXT NOT NULL,
    payload     TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lessons (
    id          INTEGER PRIMARY KEY,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS partners (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    tg_id       INTEGER,
    split       INTEGER DEFAULT 35,
    active      INTEGER DEFAULT 1,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminders (
    tg_id       INTEGER NOT NULL,
    kind        TEXT NOT NULL,
    sent_at     TEXT NOT NULL,
    PRIMARY KEY (tg_id, kind)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sum_from_payload(payload: str) -> float:
    if not payload:
        return 0.0
    for part in payload.split():
        if part.startswith("sum="):
            try:
                return float(part[4:].replace(",", "."))
            except ValueError:
                return 0.0
    return 0.0


class Database:
    """Небольшая обёртка над sqlite3. Операции короткие, вызываются из хендлеров напрямую."""

    def __init__(self, path: str = "bot.db") -> None:
        self.path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def init(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(SCHEMA)
            columns = {row[1] for row in self._conn.execute("PRAGMA table_info(users)")}
            if "partner_id" not in columns:
                self._conn.execute("ALTER TABLE users ADD COLUMN partner_id INTEGER")

    # ── users ────────────────────────────────────────────────────────────

    def upsert_user(
        self,
        tg_id: int,
        username: Optional[str],
        source: str = "",
        partner_id: Optional[int] = None,
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO users (tg_id, username, source, partner_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(tg_id) DO UPDATE SET
                    username = excluded.username,
                    source = CASE
                        WHEN users.source IS NULL OR users.source = ''
                        THEN excluded.source ELSE users.source END,
                    partner_id = CASE
                        WHEN users.partner_id IS NULL THEN excluded.partner_id
                        ELSE users.partner_id END
                """,
                (tg_id, username or "", source or "", partner_id, _now()),
            )

    # ── partners ─────────────────────────────────────────────────────────

    def add_partner(
        self, partner_id: int, name: str, split: int = 35, tg_id: Optional[int] = None
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO partners (id, name, tg_id, split, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    split = excluded.split,
                    tg_id = COALESCE(excluded.tg_id, partners.tg_id)
                """,
                (partner_id, name, tg_id, split, _now()),
            )

    def get_partner(self, partner_id: int) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute("SELECT * FROM partners WHERE id = ?", (partner_id,)).fetchone()

    def set_partner_tg(self, partner_id: int, tg_id: int) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE partners SET tg_id = ? WHERE id = ?", (tg_id, partner_id)
            )
            return cur.rowcount > 0

    def partner_by_tg(self, tg_id: int) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(
                "SELECT * FROM partners WHERE tg_id = ? AND active = 1", (tg_id,)
            ).fetchone()

    def partners(self) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM partners ORDER BY id").fetchall()
        return list(rows)

    def partner_stats(self, partner_id: int, days: int = 30) -> dict[str, Any]:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        with self._lock:
            users = self._conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE partner_id = ? AND created_at >= ?",
                (partner_id, since),
            ).fetchone()["n"]
            clicks = self._conn.execute(
                """SELECT COUNT(*) AS n FROM clicks
                   JOIN users ON users.tg_id = clicks.tg_id
                   WHERE users.partner_id = ? AND clicks.created_at >= ?""",
                (partner_id, since),
            ).fetchone()["n"]
            rows = self._conn.execute(
                """SELECT events.type, events.payload FROM events
                   JOIN users ON users.tg_id = events.tg_id
                   WHERE users.partner_id = ? AND events.created_at >= ?""",
                (partner_id, since),
            ).fetchall()

        counts: dict[str, int] = {}
        deposits = 0.0
        for row in rows:
            counts[row["type"]] = counts.get(row["type"], 0) + 1
            deposits += _sum_from_payload(row["payload"])
        return {
            "users": users,
            "clicks": clicks,
            "regs": counts.get("reg", 0),
            "ftds": counts.get("ftd", 0),
            "deposits": round(deposits, 2),
            "days": days,
        }

    def get_user(self, tg_id: int) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute("SELECT * FROM users WHERE tg_id = ?", (tg_id,)).fetchone()

    def set_adult(self, tg_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE users SET is_adult = 1, stage = 'adult' WHERE tg_id = ?", (tg_id,))

    def set_stage(self, tg_id: int, stage: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE users SET stage = ? WHERE tg_id = ?", (stage, tg_id))

    def is_adult(self, tg_id: int) -> bool:
        row = self.get_user(tg_id)
        return bool(row and row["is_adult"])

    def active_user_ids(self) -> list[int]:
        with self._lock:
            rows = self._conn.execute("SELECT tg_id FROM users WHERE active = 1").fetchall()
        return [row["tg_id"] for row in rows]

    def deactivate_user(self, tg_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE users SET active = 0 WHERE tg_id = ?", (tg_id,))

    # ── signals ──────────────────────────────────────────────────────────

    def add_signal(
        self,
        pair: str,
        direction: str,
        expiry: str,
        entry: Optional[float] = None,
        level: Optional[float] = None,
        comment: str = "",
    ) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                """INSERT INTO signals (pair, direction, expiry, entry, level, comment, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (pair, direction, expiry, entry, level, comment, _now()),
            )
            return int(cur.lastrowid)

    def get_signal(self, signal_id: int) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute("SELECT * FROM signals WHERE id = ?", (signal_id,)).fetchone()

    def close_signal(self, signal_id: int, result: str) -> bool:
        if result not in ("win", "lose", "void"):
            raise ValueError("result must be win/lose/void")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE signals SET result = ?, closed_at = ? WHERE id = ? AND result IS NULL",
                (result, _now(), signal_id),
            )
            return cur.rowcount > 0

    def recent_signals(self, limit: int = 10) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM signals ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return list(rows)

    def mark_delivered(self, signal_id: int, tg_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO deliveries (signal_id, tg_id, sent_at) VALUES (?, ?, ?)",
                (signal_id, tg_id, _now()),
            )

    def stats(self, days: int = 30) -> dict[str, Any]:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        with self._lock:
            row = self._conn.execute(
                """SELECT COUNT(*) AS total,
                          COALESCE(SUM(result = 'win'), 0) AS wins,
                          COALESCE(SUM(result = 'lose'), 0) AS losses
                   FROM signals
                   WHERE result IN ('win', 'lose') AND created_at >= ?""",
                (since,),
            ).fetchone()
        total, wins, losses = row["total"], row["wins"], row["losses"]
        winrate = round(wins / total * 100, 1) if total else 0.0
        return {"total": total, "wins": wins, "losses": losses, "winrate": winrate, "days": days}

    def stats_by_pair(self, days: int = 30) -> list[sqlite3.Row]:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        with self._lock:
            rows = self._conn.execute(
                """SELECT pair, COUNT(*) AS total,
                          COALESCE(SUM(result = 'win'), 0) AS wins
                   FROM signals
                   WHERE result IN ('win', 'lose') AND created_at >= ?
                   GROUP BY pair ORDER BY total DESC""",
                (since,),
            ).fetchall()
        return list(rows)

    def export_signals_csv(self) -> str:
        with self._lock:
            rows = self._conn.execute(
                """SELECT id, created_at, pair, direction, expiry, entry, level,
                          comment, result, closed_at
                   FROM signals ORDER BY id"""
            ).fetchall()
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            ["id", "created_at", "pair", "direction", "expiry", "entry", "level", "comment", "result", "closed_at"]
        )
        for row in rows:
            writer.writerow([row[k] for k in row.keys()])
        return buf.getvalue()

    # ── tracking ─────────────────────────────────────────────────────────

    def log_click(self, tg_id: int, broker: str, subid: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO clicks (tg_id, broker, subid, created_at) VALUES (?, ?, ?, ?)",
                (tg_id, broker, subid, _now()),
            )

    def log_event(self, tg_id: Optional[int], event_type: str, payload: str = "") -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO events (tg_id, type, payload, created_at) VALUES (?, ?, ?, ?)",
                (tg_id, event_type, payload, _now()),
            )

    def event_counts(self) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT type, COUNT(*) AS total FROM events GROUP BY type ORDER BY total DESC"
            ).fetchall()
        return list(rows)

    def clicks_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS total FROM clicks").fetchone()
        return int(row["total"])

    # ── reminders ────────────────────────────────────────────────────────

    def user_activity(self) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT u.tg_id, u.created_at, u.active,
                       (SELECT MIN(e.created_at) FROM events e
                        WHERE e.tg_id = u.tg_id AND e.type = 'reg') AS reg_at,
                       (SELECT MIN(e.created_at) FROM events e
                        WHERE e.tg_id = u.tg_id AND e.type = 'ftd') AS ftd_at,
                       (SELECT COUNT(*) FROM clicks c WHERE c.tg_id = u.tg_id) AS clicks
                FROM users u
                """
            ).fetchall()
        return list(rows)

    def reminder_sent(self, tg_id: int, kind: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM reminders WHERE tg_id = ? AND kind = ?", (tg_id, kind)
            ).fetchone()
        return row is not None

    def mark_reminder(self, tg_id: int, kind: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO reminders (tg_id, kind, sent_at) VALUES (?, ?, ?)",
                (tg_id, kind, _now()),
            )

    # ── lessons ──────────────────────────────────────────────────────────

    def seed_lessons(self, lessons: list[dict[str, str]]) -> None:
        with self._lock, self._conn:
            for item in lessons:
                self._conn.execute(
                    """INSERT INTO lessons (id, title, body) VALUES (?, ?, ?)
                       ON CONFLICT(id) DO UPDATE SET title = excluded.title, body = excluded.body""",
                    (int(item["id"]), item["title"], item["body"]),
                )

    def lessons(self) -> list[sqlite3.Row]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM lessons ORDER BY id").fetchall()
        return list(rows)

    def lesson(self, lesson_id: int) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute("SELECT * FROM lessons WHERE id = ?", (lesson_id,)).fetchone()
