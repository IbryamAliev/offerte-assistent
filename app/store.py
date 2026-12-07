"""SQLite storage: one row per request, plus the price list. Documents are kept as JSON."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .examples import SEED, load_examples, load_seed, text_of
from .reading import Reading, build

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    channel TEXT NOT NULL,
    text TEXT NOT NULL,
    file BLOB,
    read_by TEXT,      -- 'demo', 'hand' or a model name; NULL = not read yet
    read_error TEXT,
    content TEXT,      -- JSON: facts, flags, draft
    number TEXT,       -- quote number, given at the first approval and kept
    approved TEXT      -- JSON: the quote exactly as approved
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self.db() as db:
            db.executescript(SCHEMA)
            fresh = db.execute("SELECT 1 FROM settings WHERE key = 'services'").fetchone() is None
        if fresh:
            self.reset()

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def reset(self):
        services = load_seed("pricelist.json")
        now = datetime.now(timezone.utc)
        with self.db() as db:
            db.execute("DELETE FROM requests")
            db.execute("DELETE FROM sqlite_sequence")
            db.execute("DELETE FROM settings")
            db.execute("INSERT INTO settings VALUES ('services', ?)", [json.dumps(services)])
            for e in load_examples():
                text = text_of(e)
                content = build(Reading(**e["reading"]), text, services) if e["read"] else None
                db.execute(
                    "INSERT INTO requests (created_at, channel, text, file, read_by, content) VALUES (?, ?, ?, ?, ?, ?)",
                    [(now - timedelta(hours=e["hours_ago"])).isoformat(timespec="seconds"), e["channel"], text,
                     (SEED / e["file"]).read_bytes() if "file" in e else None,
                     "demo" if content else None, content and json.dumps(content)])

    # --- price list ---

    def services(self) -> list:
        with self.db() as db:
            return json.loads(db.execute("SELECT value FROM settings WHERE key = 'services'").fetchone()[0])

    def save_services(self, services: list):
        with self.db() as db:
            db.execute("UPDATE settings SET value = ? WHERE key = 'services'", [json.dumps(services)])

    # --- requests ---

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        record = dict(row)
        for column in ("content", "approved"):
            record[column] = json.loads(record[column]) if record[column] else None
        return record

    def all(self) -> list:
        with self.db() as db:
            return [self._row(r) for r in db.execute("SELECT * FROM requests ORDER BY created_at DESC, id DESC")]

    def get(self, rid: int) -> Optional[dict]:
        with self.db() as db:
            row = db.execute("SELECT * FROM requests WHERE id = ?", [rid]).fetchone()
        return self._row(row) if row else None

    def add(self, channel: str, text: str, file: Optional[bytes] = None) -> int:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.db() as db:
            return db.execute("INSERT INTO requests (created_at, channel, text, file) VALUES (?, ?, ?, ?)",
                              [now, channel, text, file]).lastrowid

    def update(self, rid: int, **values):
        for column in ("content", "approved"):
            if values.get(column) is not None:
                values[column] = json.dumps(values[column])
        columns = ", ".join(f"{name} = ?" for name in values)
        with self.db() as db:
            db.execute(f"UPDATE requests SET {columns} WHERE id = ?", [*values.values(), rid])

    def next_number(self, year: int) -> str:
        with self.db() as db:
            last = db.execute("SELECT MAX(number) FROM requests WHERE number LIKE ?", [f"{year}-%"]).fetchone()[0]
        return f"{year}-{(int(last.split('-')[1]) if last else 0) + 1:03d}"
