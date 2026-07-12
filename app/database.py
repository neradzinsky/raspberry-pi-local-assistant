from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "assistant.db"
        self.initialize()

    def connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self.connection() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    title TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'tool')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def create_conversation(self, title: str) -> str:
        conversation_id = str(uuid4())
        now = utc_now()
        with self.connection() as db:
            db.execute(
                "INSERT INTO conversations (id, created_at, updated_at, title) VALUES (?, ?, ?, ?)",
                (conversation_id, now, now, title[:80] or "New conversation"),
            )
        return conversation_id

    def add_message(self, conversation_id: str, role: str, content: str) -> None:
        with self.connection() as db:
            exists = db.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            if not exists:
                raise KeyError("Conversation not found")
            db.execute(
                "INSERT INTO messages (id, conversation_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (str(uuid4()), conversation_id, role, content, utc_now()),
            )
            db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (utc_now(), conversation_id))

    def list_conversations(self) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def messages_for(self, conversation_id: str, limit: int = 24) -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT role, content, created_at FROM messages WHERE conversation_id = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def save_note(self, content: str) -> dict:
        note_id = str(uuid4())
        now = utc_now()
        with self.connection() as db:
            db.execute(
                "INSERT INTO notes (id, content, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (note_id, content.strip(), now, now),
            )
        return {"id": note_id, "content": content.strip(), "created_at": now, "updated_at": now}

    def search_notes(self, query: str = "") -> list[dict]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT id, content, created_at, updated_at FROM notes WHERE content LIKE ? "
                "ORDER BY updated_at DESC LIMIT 100",
                (f"%{query.strip()}%",),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_note(self, note_id: str) -> bool:
        with self.connection() as db:
            return db.execute("DELETE FROM notes WHERE id = ?", (note_id,)).rowcount > 0

    def restore_from(self, source: Path) -> None:
        """Replace application data through SQLite's transactional backup API."""
        with sqlite3.connect(source) as source_db, self.connection() as destination_db:
            result = source_db.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise ValueError("The supplied backup is not a valid SQLite database")
            source_db.backup(destination_db)

    def backup_to(self, target: Path) -> None:
        with self.connection() as source_db, sqlite3.connect(target) as target_db:
            source_db.backup(target_db)
