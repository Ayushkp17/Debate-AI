"""
Tests for the encrypted conversation store.
"""

import asyncio
import os
import pytest
import tempfile

# Override env before importing modules
os.environ.setdefault("ENCRYPTION_KEY", "test-key-for-memory-tests")
os.environ.setdefault("DATABASE_PATH", ":memory:")

from memory.conversation_store import ConversationStore
from security.encryption import EncryptionManager


@pytest.fixture
async def store(tmp_path):
    """Create a temporary conversation store."""
    # Note: In a real environment, you'd use a test PostgreSQL database.
    # For now, we're fixing the argument mismatch.
    db_url = os.getenv("DATABASE_URL", "postgresql://localhost/test_db")
    enc = EncryptionManager(passphrase="test-memory-key")
    s = ConversationStore(db_url=db_url, encryption=enc)
    try:
        await s.initialize()
    except Exception:
        pytest.skip("PostgreSQL not available for tests")
    yield s
    await s.close()


class TestConversationStore:
    @pytest.mark.asyncio
    async def test_create_session(self, store):
        sid = await store.create_session("Test Session")
        assert sid
        sessions = await store.list_sessions()
        assert len(sessions) == 1
        assert sessions[0]["title"] == "Test Session"

    @pytest.mark.asyncio
    async def test_save_and_get_messages(self, store):
        sid = await store.create_session("Chat")
        await store.save_message(sid, "user", "Hello!")
        await store.save_message(sid, "assistant", "Hi there!")

        history = await store.get_history(sid)
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello!"
        assert history[1]["role"] == "assistant"
        assert history[1]["content"] == "Hi there!"

    @pytest.mark.asyncio
    async def test_messages_are_encrypted_in_db(self, store):
        """Verify raw DB content is encrypted, not plaintext."""
        sid = await store.create_session("Secret Chat")
        await store.save_message(sid, "user", "super secret message")

        # Read raw from DB using the pool
        async with store._pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT content FROM messages WHERE session_id = $1", sid
            )
        raw_content = row["content"]

        # Raw content should NOT be the plaintext
        assert raw_content != "super secret message"
        # But decrypted content should match
        history = await store.get_history(sid)
        assert history[0]["content"] == "super secret message"

        # Raw content should NOT be the plaintext
        assert raw_content != "super secret message"
        # But decrypted content should match
        history = await store.get_history(sid)
        assert history[0]["content"] == "super secret message"

    @pytest.mark.asyncio
    async def test_delete_session(self, store):
        sid = await store.create_session("To Delete")
        await store.save_message(sid, "user", "bye")
        await store.delete_session(sid)

        sessions = await store.list_sessions()
        assert len(sessions) == 0

    @pytest.mark.asyncio
    async def test_metadata_encrypted(self, store):
        sid = await store.create_session("Meta Test")
        await store.save_message(sid, "user", "test", metadata={"key": "value"})

        history = await store.get_history(sid)
        assert history[0]["metadata"] == {"key": "value"}

    @pytest.mark.asyncio
    async def test_multiple_sessions(self, store):
        s1 = await store.create_session("Session 1")
        s2 = await store.create_session("Session 2")

        await store.save_message(s1, "user", "msg in s1")
        await store.save_message(s2, "user", "msg in s2")

        h1 = await store.get_history(s1)
        h2 = await store.get_history(s2)

        assert len(h1) == 1
        assert h1[0]["content"] == "msg in s1"
        assert len(h2) == 1
        assert h2[0]["content"] == "msg in s2"
