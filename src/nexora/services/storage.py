from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from nexora.models import Conversation, Message, Project


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Storage:
    def __init__(self, database_file: Path) -> None:
        self.database_file = database_file
        self.database_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_file, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._lock, self._connection() as connection:
            connection.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    path TEXT NOT NULL UNIQUE,
                    added_at TEXT NOT NULL,
                    last_opened_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    attachment_path TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_project_updated
                    ON conversations(project_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON messages(conversation_id, id);
                """
            )

    def add_project(self, folder: Path) -> Project:
        resolved = folder.expanduser().resolve(strict=True)
        if not resolved.is_dir():
            raise ValueError("Selected project is not a folder.")
        timestamp = _now()
        with self._lock, self._connection() as connection:
            connection.execute(
                """
                INSERT INTO projects(name, path, added_at, last_opened_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET last_opened_at=excluded.last_opened_at
                """,
                (resolved.name, str(resolved), timestamp, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM projects WHERE path = ?", (str(resolved),)
            ).fetchone()
        assert row is not None
        return Project(**dict(row))

    def list_projects(self) -> list[Project]:
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                "SELECT * FROM projects ORDER BY last_opened_at DESC, name COLLATE NOCASE"
            ).fetchall()
        return [Project(**dict(row)) for row in rows]

    def touch_project(self, project_id: int) -> None:
        with self._lock, self._connection() as connection:
            connection.execute(
                "UPDATE projects SET last_opened_at = ? WHERE id = ?", (_now(), project_id)
            )

    def create_conversation(self, project_id: int, title: str = "New task") -> int:
        timestamp = _now()
        with self._lock, self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO conversations(project_id, title, created_at, updated_at)
                VALUES(?, ?, ?, ?)
                """,
                (project_id, title.strip() or "New task", timestamp, timestamp),
            )
            return int(cursor.lastrowid)

    def list_conversations(self, project_id: int) -> list[Conversation]:
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                """
                SELECT
                    conversations.*,
                    COUNT(messages.id) AS message_count,
                    COALESCE((
                        SELECT recent.content
                        FROM messages AS recent
                        WHERE recent.conversation_id = conversations.id
                        ORDER BY recent.id DESC
                        LIMIT 1
                    ), '') AS last_message
                FROM conversations
                LEFT JOIN messages ON messages.conversation_id = conversations.id
                WHERE conversations.project_id = ?
                GROUP BY conversations.id
                ORDER BY conversations.updated_at DESC, conversations.id DESC
                """,
                (project_id,),
            ).fetchall()
        return [Conversation(**dict(row)) for row in rows]

    def rename_conversation(self, conversation_id: int, project_id: int, title: str) -> None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Task name cannot be empty.")
        if len(clean_title) > 120:
            raise ValueError("Task name must be 120 characters or fewer.")
        with self._lock, self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE conversations
                SET title = ?, updated_at = ?
                WHERE id = ? AND project_id = ?
                """,
                (clean_title, _now(), conversation_id, project_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("That task no longer exists in this project.")

    def delete_conversation(self, conversation_id: int, project_id: int) -> None:
        with self._lock, self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM conversations WHERE id = ? AND project_id = ?",
                (conversation_id, project_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("That task no longer exists in this project.")

    def save_message(self, conversation_id: int, message: Message) -> None:
        with self._lock, self._connection() as connection:
            connection.execute(
                """
                INSERT INTO messages(conversation_id, role, content, attachment_path, created_at)
                VALUES(?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    message.role,
                    message.content,
                    message.attachment_path,
                    message.created_at or _now(),
                ),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (_now(), conversation_id),
            )

    def load_messages(self, conversation_id: int) -> list[Message]:
        with self._lock, self._connection() as connection:
            rows = connection.execute(
                "SELECT role, content, created_at, attachment_path FROM messages "
                "WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            ).fetchall()
        return [Message(**dict(row)) for row in rows]
