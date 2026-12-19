"""
Encrypted conversation store — persists chat history in PostgreSQL
with AES encryption on all content fields. Also manages user profiles.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

import asyncpg

from security.encryption import EncryptionManager, get_encryption_manager
from config.settings import get_settings


class ConversationStore:
    """Async PostgreSQL-backed, encrypted conversation store with user management."""

    def __init__(
        self,
        db_url: str | None = None,
        encryption: EncryptionManager | None = None,
    ):
        settings = get_settings()
        self.db_url = db_url if db_url is not None else settings.database_url
        self._enc = encryption or get_encryption_manager()
        self._pool: asyncpg.Pool | None = None

    # ── Lifecycle ────────────────────────────────────────────────────

    async def initialize(self) -> None:
        """Create connection pool and tables if they don't exist."""
        if not self.db_url.strip():
            raise RuntimeError(
                "DATABASE_URL is not configured. Set it in the repository-root .env "
                "to your PostgreSQL connection string."
            )
        self._pool = await asyncpg.create_pool(self.db_url, min_size=2, max_size=10)

        async with self._pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id              TEXT PRIMARY KEY,
                    username        TEXT UNIQUE NOT NULL,
                    email           TEXT UNIQUE NOT NULL,
                    password_hash   TEXT NOT NULL,
                    security_question TEXT NOT NULL DEFAULT '',
                    security_answer_hash TEXT NOT NULL DEFAULT '',
                    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS projects (
                    id           TEXT PRIMARY KEY,
                    user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    name         TEXT NOT NULL,
                    description  TEXT NOT NULL DEFAULT '',
                    instructions TEXT NOT NULL DEFAULT '',
                    color        TEXT NOT NULL DEFAULT '#7c6deb',
                    pinned       BOOLEAN NOT NULL DEFAULT FALSE,
                    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    id          TEXT PRIMARY KEY,
                    user_id     TEXT REFERENCES users(id) ON DELETE CASCADE,
                    title       TEXT NOT NULL,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id          SERIAL PRIMARY KEY,
                    session_id  TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    role        TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    metadata    TEXT,
                    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS debate_logs (
                    id           SERIAL PRIMARY KEY,
                    session_id   TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    question     TEXT NOT NULL,
                    responses    TEXT NOT NULL,
                    bug_report   TEXT,
                    final_answer TEXT NOT NULL,
                    rounds_run   INTEGER NOT NULL,
                    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS user_keys (
                    user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    agent_name   TEXT NOT NULL,
                    api_key      TEXT NOT NULL,
                    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (user_id, agent_name)
                );
            """)

            # Migration: add project_id column to sessions if it doesn't exist
            try:
                await conn.execute("""
                    ALTER TABLE sessions ADD COLUMN IF NOT EXISTS project_id TEXT REFERENCES projects(id) ON DELETE SET NULL;
                """)
            except Exception:
                pass  # Column already exists

            # Create indexes (IF NOT EXISTS for idempotency)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE INDEX IF NOT EXISTS idx_debate_logs_session ON debate_logs(session_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project_id);
            """)

    async def close(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None

    # ── Users ────────────────────────────────────────────────────────

    async def create_user(
        self,
        username: str,
        email: str,
        password_hash: str,
        security_question: str = "",
        security_answer_hash: str = "",
    ) -> str:
        """Create a new user. Returns the user ID."""
        assert self._pool
        user_id = str(uuid.uuid4())
        async with self._pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO users (id, username, email, password_hash, security_question, security_answer_hash)
                   VALUES ($1, $2, $3, $4, $5, $6)""",
                user_id, username.lower(), email.lower(), password_hash,
                security_question, security_answer_hash,
            )
        return user_id

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        """Find a user by email."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, email, password_hash, security_question, security_answer_hash, created_at FROM users WHERE email = $1",
                email.lower(),
            )
        if not row:
            return None
        return dict(row)

    async def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        """Find a user by username."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, email, password_hash, security_question, security_answer_hash, created_at FROM users WHERE username = $1",
                username.lower(),
            )
        if not row:
            return None
        return dict(row)

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        """Find a user by ID."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, username, email, created_at FROM users WHERE id = $1",
                user_id,
            )
        if not row:
            return None
        return dict(row)

    async def update_password(self, user_id: str, new_password_hash: str) -> None:
        """Update a user's password."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE users SET password_hash = $1 WHERE id = $2",
                new_password_hash, user_id,
            )

    # ── Sessions ─────────────────────────────────────────────────────

    async def create_session(self, title: str = "New Session", user_id: str | None = None, project_id: str | None = None) -> str:
        """Create a new conversation session. Returns the session ID."""
        assert self._pool
        session_id = str(uuid.uuid4())
        encrypted_title = self._enc.encrypt(title)

        async with self._pool.acquire() as conn:
            await conn.execute(
                "INSERT INTO sessions (id, user_id, project_id, title, created_at, updated_at) VALUES ($1, $2, $3, $4, NOW(), NOW())",
                session_id, user_id, project_id, encrypted_title,
            )
        return session_id

    async def list_sessions(self, user_id: str | None = None, project_id: str | None = "UNSET") -> list[dict[str, str]]:
        """Return sessions for a user (decrypted). project_id='UNSET' means all sessions."""
        assert self._pool
        async with self._pool.acquire() as conn:
            if user_id and project_id != "UNSET":
                if project_id is None:
                    rows = await conn.fetch(
                        "SELECT id, title, project_id, created_at, updated_at FROM sessions WHERE user_id = $1 AND project_id IS NULL ORDER BY updated_at DESC",
                        user_id,
                    )
                else:
                    rows = await conn.fetch(
                        "SELECT id, title, project_id, created_at, updated_at FROM sessions WHERE user_id = $1 AND project_id = $2 ORDER BY updated_at DESC",
                        user_id, project_id,
                    )
            elif user_id:
                rows = await conn.fetch(
                    "SELECT id, title, project_id, created_at, updated_at FROM sessions WHERE user_id = $1 ORDER BY updated_at DESC",
                    user_id,
                )
            else:
                rows = await conn.fetch(
                    "SELECT id, title, project_id, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
                )

        results = []
        for row in rows:
            try:
                title = self._enc.decrypt(row["title"])
            except ValueError:
                title = row["title"]
            results.append({
                "id": row["id"],
                "title": title,
                "project_id": row["project_id"] or "",
                "created_at": row["created_at"].isoformat() if row["created_at"] else "",
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else "",
            })
        return results

    async def assign_session_to_project(self, session_id: str, project_id: str | None) -> None:
        """Move a session into (or out of) a project."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                "UPDATE sessions SET project_id = $1 WHERE id = $2",
                project_id, session_id,
            )

    async def get_session_owner(self, session_id: str) -> str | None:
        """Get the user_id that owns a session."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT user_id FROM sessions WHERE id = $1", session_id,
            )
        return row["user_id"] if row else None

    async def delete_session(self, session_id: str) -> None:
        """Delete a session and all its data."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute("DELETE FROM sessions WHERE id = $1", session_id)

    # ── Projects ──────────────────────────────────────────────────────

    async def create_project(
        self,
        user_id: str,
        name: str,
        description: str = "",
        instructions: str = "",
        color: str = "#7c6deb",
    ) -> dict[str, Any]:
        """Create a new project. Returns the project dict."""
        assert self._pool
        project_id = str(uuid.uuid4())
        async with self._pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO projects (id, user_id, name, description, instructions, color, created_at, updated_at)
                   VALUES ($1, $2, $3, $4, $5, $6, NOW(), NOW())""",
                project_id, user_id, name, description, instructions, color,
            )
        return {
            "id": project_id,
            "name": name,
            "description": description,
            "instructions": instructions,
            "color": color,
            "pinned": False,
        }

    async def list_projects(self, user_id: str) -> list[dict[str, Any]]:
        """List all projects for a user."""
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT id, name, description, instructions, color, pinned, created_at, updated_at
                   FROM projects WHERE user_id = $1
                   ORDER BY pinned DESC, updated_at DESC""",
                user_id,
            )
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "description": r["description"],
                "instructions": r["instructions"],
                "color": r["color"],
                "pinned": r["pinned"],
                "created_at": r["created_at"].isoformat() if r["created_at"] else "",
                "updated_at": r["updated_at"].isoformat() if r["updated_at"] else "",
            }
            for r in rows
        ]

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Get a single project by ID."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT id, user_id, name, description, instructions, color, pinned, created_at, updated_at FROM projects WHERE id = $1",
                project_id,
            )
        if not row:
            return None
        return dict(row)

    async def update_project(self, project_id: str, **fields) -> None:
        """Update project fields. Accepts: name, description, instructions, color, pinned."""
        assert self._pool
        allowed = {"name", "description", "instructions", "color", "pinned"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return

        set_clauses = ", ".join(f"{k} = ${i+2}" for i, k in enumerate(updates))
        values = [project_id] + list(updates.values())

        async with self._pool.acquire() as conn:
            await conn.execute(
                f"UPDATE projects SET {set_clauses}, updated_at = NOW() WHERE id = $1",
                *values,
            )

    async def delete_project(self, project_id: str) -> None:
        """Delete a project. Sessions with this project_id get set to NULL via FK."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute("DELETE FROM projects WHERE id = $1", project_id)

    async def get_project_instructions(self, project_id: str) -> str:
        """Get just the instructions for a project (for prepending to questions)."""
        assert self._pool
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT instructions FROM projects WHERE id = $1", project_id,
            )
        return row["instructions"] if row and row["instructions"] else ""

    # ── Messages ─────────────────────────────────────────────────────

    async def save_message(
        self,
        session_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Save a message (encrypted) to a session."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO messages (session_id, role, content, metadata, created_at)
                   VALUES ($1, $2, $3, $4, NOW())""",
                session_id,
                role,
                self._enc.encrypt(content),
                self._enc.encrypt(json.dumps(metadata)) if metadata else None,
            )
            await conn.execute(
                "UPDATE sessions SET updated_at = NOW() WHERE id = $1",
                session_id,
            )

    async def get_history(
        self,
        session_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Retrieve decrypted message history for a session."""
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT role, content, metadata, created_at FROM messages
                   WHERE session_id = $1 ORDER BY created_at ASC LIMIT $2""",
                session_id, limit,
            )

        results = []
        for row in rows:
            try:
                content = self._enc.decrypt(row["content"])
            except ValueError:
                content = row["content"]

            meta = None
            if row["metadata"]:
                try:
                    meta = json.loads(self._enc.decrypt(row["metadata"]))
                except (ValueError, json.JSONDecodeError):
                    meta = {}

            results.append({
                "role": row["role"],
                "content": content,
                "metadata": meta,
                "created_at": row["created_at"].isoformat() if row["created_at"] else "",
            })
        return results

    # ── User Keys ────────────────────────────────────────────────────

    async def update_user_key(self, user_id: str, agent_name: str, api_key: str) -> None:
        """Store an encrypted API key for a specific user and agent."""
        assert self._pool
        encrypted_key = self._enc.encrypt(api_key)
        async with self._pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO user_keys (user_id, agent_name, api_key, updated_at)
                   VALUES ($1, $2, $3, NOW())
                   ON CONFLICT (user_id, agent_name) 
                   DO UPDATE SET api_key = EXCLUDED.api_key, updated_at = NOW()""",
                user_id, agent_name.lower(), encrypted_key
            )

    async def get_user_keys(self, user_id: str) -> dict[str, str]:
        """Retrieve all decrypted API keys for a user."""
        assert self._pool
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT agent_name, api_key FROM user_keys WHERE user_id = $1",
                user_id
            )
        
        results = {}
        for row in rows:
            try:
                results[row["agent_name"]] = self._enc.decrypt(row["api_key"])
            except Exception:
                continue
        return results

    async def delete_user_key(self, user_id: str, agent_name: str) -> None:
        """Remove a user's API key for a specific agent."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM user_keys WHERE user_id = $1 AND agent_name = $2",
                user_id, agent_name.lower()
            )
    async def save_debate_log(
        self,
        session_id: str,
        question: str,
        responses: list[dict[str, Any]],
        final_answer: str,
        rounds_run: int,
        bug_report: dict[str, Any] | None = None,
    ) -> None:
        """Save a full debate cycle log (encrypted)."""
        assert self._pool
        async with self._pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO debate_logs (session_id, question, responses, bug_report, final_answer, rounds_run, created_at)
                   VALUES ($1, $2, $3, $4, $5, $6, NOW())""",
                session_id,
                self._enc.encrypt(question),
                self._enc.encrypt(json.dumps(responses)),
                self._enc.encrypt(json.dumps(bug_report)) if bug_report else None,
                self._enc.encrypt(final_answer),
                rounds_run,
            )
