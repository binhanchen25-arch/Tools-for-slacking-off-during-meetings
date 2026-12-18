"""Local transcript storage. Time offsets are relative to a capture session."""

from pathlib import Path
import sqlite3

HISTORY = Path.home() / "Library" / "Application Support" / "hymy" / "history.sqlite3"


class History:
    def __init__(self, path=HISTORY):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY,
                started_at TEXT NOT NULL,
                source TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS captions (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES sessions(id),
                elapsed INTEGER NOT NULL,
                text TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS captions_by_session ON captions(session_id, id);
        """)

    def add(self, session_id, started_at, source, elapsed, text):
        with self.db:
            if session_id is None:
                session_id = self.db.execute(
                    "INSERT INTO sessions (started_at, source) VALUES (?, ?)",
                    (started_at, source),
                ).lastrowid
            self.db.execute(
                "INSERT INTO captions (session_id, elapsed, text) VALUES (?, ?, ?)",
                (session_id, elapsed, text),
            )
        return session_id

    def sessions(self):
        return self.db.execute("""
            SELECT s.id, s.started_at, s.source, count(c.id)
            FROM sessions AS s JOIN captions AS c ON c.session_id = s.id
            GROUP BY s.id ORDER BY s.id DESC
        """).fetchall()

    def captions(self, session_id):
        return self.db.execute(
            "SELECT elapsed, text FROM captions WHERE session_id = ? ORDER BY id",
            (session_id,),
        ).fetchall()
