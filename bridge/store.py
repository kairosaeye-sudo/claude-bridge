from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.row_factory = sqlite3.Row
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                prompt TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                reply TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                finished_at REAL
            )
            """
        )
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(job_id) REFERENCES jobs(id)
            )
            """
        )
        self._db.commit()

    def add_job(
        self,
        *,
        channel_id: int,
        user_id: int,
        kind: str,
        prompt: str = "",
    ) -> int:
        cur = self._db.execute(
            "INSERT INTO jobs (channel_id, user_id, kind, prompt, status, created_at) "
            "VALUES (?, ?, ?, ?, 'running', ?)",
            (channel_id, user_id, kind, prompt, time.time()),
        )
        self._db.commit()
        return int(cur.lastrowid)

    def finish_job(
        self,
        job_id: int,
        *,
        status: str,
        reply: str = "",
        error: str = "",
    ) -> None:
        self._db.execute(
            "UPDATE jobs SET status = ?, reply = ?, error = ?, finished_at = ? WHERE id = ?",
            (status, reply, error, time.time(), job_id),
        )
        self._db.commit()

    def add_message(self, job_id: int, role: str, content: str) -> None:
        self._db.execute(
            "INSERT INTO messages (job_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (job_id, role, content, time.time()),
        )
        self._db.commit()

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self._db.execute(
            "SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
