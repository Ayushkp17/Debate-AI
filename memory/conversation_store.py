"""
Encrypted conversation store — persists chat history in SQLite
with AES encryption on all content fields.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import aiosqlite

from security.encryption import EncryptionManager, get_encryption_manager
from config.settings import get_settings


class ConversationStore:
    """Async SQLite-backed, encrypted conversation store."""

    def __init__(
        self,
        db_path: str | None = None,
        encryption: EncryptionManager | None = None,
    ):
        settings = get_settings()
        self.db_path = db_path or settings.database_path
        self._enc = encryption or get_encryption_manager()
        self._db: aiosqlite.Connection | None = None

    # ── Lifecycle ────────────────────────────────────────────────────

    async def initialize(self) -> None:
        """Create the database and tables if they don't exist."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = await aiosqlite.connect(self.db_path)
        await self._db.execute("PRAGMA journal_mode=WAL")
        await self._db.execute("PRAGMA foreign_keys=ON")

        await self._db.executescript("""
            CREATE TABLE IF NOT EXISTS sessions (
                id          TEXT PRIMARY KEY,
                title       TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                role        TEXT NOT NULL,
                content     TEXT NOT NULL,
                metadata    TEXT,
                created_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS debate_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                question    TEXT NOT NULL,
                responses   TEXT NOT NULL,
                bug_report  TEXT,
                final_answer TEXT NOT NULL,
                rounds_run  INTEGER NOT NULL,
                created_at  TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_messages_session
                ON messages(session_id);

            CREATE INDEX IF NOT EXISTS idx_debate_logs_session
                ON debate_logs(session_id);
        """)
        await self._db.commit()

    async def close(self) -> None:
        if self._db:
            await self._db.close()
            self._db = None

    # ── Sessions ─────────────────────────────────────────────────────

    async def create_session(self, title: str = "New Session") -> str:
        """Create a new conversation session. Returns the session ID."""
        assert self._db
        session_id = str(uuid.uuid4())
        now = datetime.utcnow().isoformat()
        encrypted_title = self._enc.encrypt(title)

        await self._db.execute(
            "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (session_id, encrypted_title, now, now),
        )
        await self._db.commit()
        return session_id

    async def list_sessions(self) -> list[dict[str, str]]:
        """Return all sessions (decrypted)."""
        assert self._db
        cursor = await self._db.execute(
            "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
        )
        rows = await cursor.fetchall()
        results = []
        for row in rows:
            try:
                title = self._enc.decrypt(row[1])
            except ValueError:
                title = row[1]  # fallback if not encrypted
            results.append({
                "id": row[0],
                "title": title,
                "created_at": row[2],
                "updated_at": row[3],
            })
        return results

    async def delete_session(self, session_id: str) -> None:
        """Delete a session and all its data."""
        assert self._db
        await self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await self._db.commit()

    # ── Messages ─────────────────────────────────────────────────────

    async def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Save a message (encrypted) to a session."""
        assert self._db
        now = datetime.utcnow().isoformat()

        await self._db.execute(
            "INSERT INTO messages (session_id, role, content, metadata, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                session_id,
                role,
                self._enc.encrypt(content),
                self._enc.encrypt(json.dumps(metadata)) if metadata else None,
                now,
            ),
        )
        # Update session timestamp
        await self._db.execute(
            "UPDATE sessions SET updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        await self._db.commit()

    async def get_history(
        self,
        session_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Retrieve decrypted message history for a session."""
        assert self._db
        cursor = await self._db.execute(
            "SELECT role, content, metadata, created_at FROM messages "
            "WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit),
        )
        rows = await cursor.fetchall()
        results = []
        for row in rows:
            try:
                content = self._enc.decrypt(row[1])
            except ValueError:
                content = row[1]

            meta = None
            if row[2]:
                try:
                    meta = json.loads(self._enc.decrypt(row[2]))
                except (ValueError, json.JSONDecodeError):
                    meta = {}

            results.append({
                "role": row[0],
                "content": content,
                "metadata": meta,
                "created_at": row[3],
            })
        return results

    # ── Debate logs ──────────────────────────────────────────────────

    async def save_debate_log(
        self,
        session_id: str,
        question: str,
        responses: list[dict],
        bug_report: dict | None,
        final_answer: str,
        rounds_run: int,
    ) -> None:
        """Save a full debate log entry (encrypted)."""
        assert self._db
        now = datetime.utcnow().isoformat()

        await self._db.execute(
            "INSERT INTO debate_logs "
            "(session_id, question, responses, bug_report, final_answer, rounds_run, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                self._enc.encrypt(question),
                self._enc.encrypt(json.dumps(responses)),
                self._enc.encrypt(json.dumps(bug_report)) if bug_report else None,
                self._enc.encrypt(final_answer),
                rounds_run,
                now,
            ),
        )
        await self._db.commit()
