"""A log that shows if anyone changed it. Every entry includes the hash of the one before."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS audit (
    number INTEGER PRIMARY KEY,
    created REAL NOT NULL,
    session TEXT NOT NULL,
    body TEXT NOT NULL,
    previous TEXT NOT NULL,
    hash TEXT NOT NULL
)"""
START = "0" * 64


def _hash(number: int, created: float, session: str, body: str, previous: str) -> str:
    text = json.dumps([number, created, session, body, previous])
    return hashlib.sha256(text.encode()).hexdigest()


class Audit:
    def __init__(self, path: str):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(SCHEMA)

    def add(self, session: str, body: dict) -> int:
        with self.lock, self.db:
            last = self.db.execute("SELECT number, hash FROM audit ORDER BY number DESC LIMIT 1")
            last = last.fetchone()
            number, previous = (last["number"] + 1, last["hash"]) if last else (1, START)
            created, text = time.time(), json.dumps(body, sort_keys=True, ensure_ascii=False)
            self.db.execute(
                "INSERT INTO audit VALUES (?, ?, ?, ?, ?, ?)",
                (
                    number,
                    created,
                    session,
                    text,
                    previous,
                    _hash(number, created, session, text, previous),
                ),
            )
        return number

    def broken_at(self) -> int | None:
        """The first entry that does not fit the chain, or None when the log is intact."""
        with self.lock:
            rows = self.db.execute("SELECT * FROM audit ORDER BY number").fetchall()
        previous = START
        for expected, row in enumerate(rows, 1):
            right = _hash(row["number"], row["created"], row["session"], row["body"], previous)
            if row["number"] != expected or row["previous"] != previous or row["hash"] != right:
                return expected
            previous = row["hash"]
        return None

    def recent(self, limit: int = 50, session: str | None = None) -> list[dict]:
        where, values = ("WHERE session = ?", [session]) if session else ("", [])
        with self.lock:
            rows = self.db.execute(
                f"SELECT * FROM audit {where} ORDER BY number DESC LIMIT ?", [*values, limit]
            ).fetchall()
        return [
            {
                "number": r["number"],
                "created": r["created"],
                "session": r["session"],
                "hash": r["hash"],
                **json.loads(r["body"]),
            }
            for r in rows
        ]

    def close(self) -> None:
        self.db.close()
