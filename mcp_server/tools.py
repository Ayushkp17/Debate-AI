"""
MCP tools — exposed capabilities for external LLM clients.
"""

from __future__ import annotations

from typing import Any

from core.orchestrator import Orchestrator

# Module-level orchestrator (initialised by the server)
_orchestrator: Orchestrator | None = None


async def get_orchestrator() -> Orchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = Orchestrator()
        await _orchestrator.initialize()
    return _orchestrator


async def tool_ask_agents(question: str, session_id: str | None = None) -> dict[str, Any]:
    """
    Submit a question for multi-agent debate.

    The question is sent to Gemini, ChatGPT, and Claude who debate
    the answer across multiple rounds. Codex then reviews for bugs.
    The final consensus answer is returned.

    Args:
        question: The question to debate.
        session_id: Optional session ID for conversation continuity.

    Returns:
        Dict with answer, session_id, and debug info.
    """
    orch = await get_orchestrator()
    return await orch.ask(question, session_id)


async def tool_get_history(session_id: str) -> list[dict[str, Any]]:
    """
    Retrieve conversation history for a session.

    Args:
        session_id: The session to retrieve history for.

    Returns:
        List of messages with role, content, and timestamps.
    """
    orch = await get_orchestrator()
    return await orch.get_history(session_id)


async def tool_list_sessions() -> list[dict[str, str]]:
    """
    List all conversation sessions.

    Returns:
        List of sessions with id, title, and timestamps.
    """
    orch = await get_orchestrator()
    return await orch.get_sessions()


async def tool_clear_session(session_id: str) -> dict[str, str]:
    """
    Delete a session and all its conversation data.

    Args:
        session_id: The session to delete.

    Returns:
        Confirmation message.
    """
    orch = await get_orchestrator()
    await orch.clear_session(session_id)
    return {"status": "deleted", "session_id": session_id}
