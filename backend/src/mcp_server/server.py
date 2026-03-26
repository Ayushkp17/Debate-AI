"""
MCP Server — exposes the multi-agent debate system via the
Model Context Protocol using FastMCP.

Run:
    python -m mcp_server.server
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP

from mcp_server.tools import (
    tool_ask_agents,
    tool_get_history,
    tool_list_sessions,
    tool_clear_session,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
logger = logging.getLogger("mcp_server")

# ── Create the MCP server ────────────────────────────────────────────

mcp = FastMCP(
    "Multi-Agent Debate System",
    instructions=(
        "A multi-agent AI system where Gemini, ChatGPT, Claude, and Codex "
        "debate questions to produce optimal answers."
    ),
)


# ── Register tools ───────────────────────────────────────────────────

@mcp.tool()
async def ask_agents(question: str, session_id: str = "") -> str:
    """
    Submit a question for multi-agent debate.

    Gemini, ChatGPT, and Claude debate your question across multiple
    rounds. Codex reviews for bugs. Returns the consensus answer.

    Args:
        question: The question to ask.
        session_id: Optional ID for conversation continuity.
    """
    result = await tool_ask_agents(question, session_id or None)
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
async def get_history(session_id: str) -> str:
    """
    Get conversation history for a session.

    Args:
        session_id: The session ID.
    """
    history = await tool_get_history(session_id)
    return json.dumps(history, indent=2, default=str)


@mcp.tool()
async def list_sessions() -> str:
    """List all conversation sessions."""
    sessions = await tool_list_sessions()
    return json.dumps(sessions, indent=2, default=str)


@mcp.tool()
async def clear_session(session_id: str) -> str:
    """
    Delete a session and all its data.

    Args:
        session_id: The session to delete.
    """
    result = await tool_clear_session(session_id)
    return json.dumps(result, indent=2)


# ── Resources ────────────────────────────────────────────────────────

@mcp.resource("debate://status")
async def get_status() -> str:
    """Get the current status of the debate system."""
    from config.settings import get_settings
    settings = get_settings()
    status = {
        "available_agents": settings.get_available_agents(),
        "debate_rounds": settings.debate_rounds,
        "encryption": "enabled",
    }
    return json.dumps(status, indent=2)


# ── Entry point ──────────────────────────────────────────────────────

def main():
    """Run the MCP server using stdio transport."""
    logger.info("Starting Multi-Agent Debate MCP Server...")
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
