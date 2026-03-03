"""
Main orchestrator — ties together agents, debate manager, memory, and security.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from agents.gemini_agent import GeminiAgent
from agents.chatgpt_agent import ChatGPTAgent
from agents.claude_agent import ClaudeAgent
from agents.codex_agent import CodexAgent
from agents.apifreellm_agent import APIFreeLLMAgent
from agents.base_agent import BaseAgent
from core.debate_manager import DebateManager
from memory.conversation_store import ConversationStore
from memory.context_manager import ContextManager
from security.sanitizer import sanitize_input, sanitize_output
from config.settings import get_settings

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    Top-level orchestrator.

    Usage:
        orch = Orchestrator()
        await orch.initialize()
        result = await orch.ask("What is quantum computing?", session_id="...")
        await orch.shutdown()
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._store = ConversationStore()
        self._context_mgr = ContextManager()
        self._agents: list[BaseAgent] = []
        self._codex: CodexAgent | None = None
        self._debate_mgr: DebateManager | None = None
        self._initialized = False

    # ── Lifecycle ────────────────────────────────────────────────────

    async def initialize(self) -> None:
        """Initialise database, agents, and debate manager."""
        await self._store.initialize()

        # Build list of available agents based on configured API keys
        available = self._settings.get_available_agents()
        logger.info(f"Available agents: {available}")

        if "gemini" in available:
            self._agents.append(GeminiAgent())
        if "chatgpt" in available:
            self._agents.append(ChatGPTAgent())
        if "claude" in available:
            self._agents.append(ClaudeAgent())
        if "apifreellm" in available:
            self._agents.append(APIFreeLLMAgent())

        if not self._agents:
            logger.warning(
                "No agents available! Configure at least one API key in .env"
            )

        # Codex uses the OpenAI key
        if "codex" in available:
            self._codex = CodexAgent()
        else:
            self._codex = None
            logger.warning("Codex agent not available — bug checking disabled.")

        # Assemble debate manager (works with or without Codex)
        if self._agents:
            self._debate_mgr = DebateManager(
                agents=self._agents,
                codex=self._codex,
                synthesiser=self._agents[-1],
            )

        self._initialized = True
        logger.info(
            f"Orchestrator ready — {len(self._agents)} agents, "
            f"codex={'yes' if self._codex else 'no'}"
        )

    async def shutdown(self) -> None:
        """Clean up resources."""
        await self._store.close()
        self._initialized = False

    # ── Public API ───────────────────────────────────────────────────

    async def ask(
        self,
        question: str,
        session_id: str | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
        file_data: bytes | None = None,
        file_name: str | None = None,
    ) -> dict[str, Any]:
        """
        Submit a question for multi-agent debate.

        Args:
            question:   The user's question.
            session_id: Optional session ID for conversation continuity.

        Returns:
            Dict with 'answer', 'session_id', 'debug' info.
        """
        assert self._initialized, "Call initialize() first."

        # ── Sanitise input ───────────────────────────────────────────
        question, warnings = sanitize_input(question)
        if warnings:
            logger.warning(f"Input sanitisation warnings: {warnings}")

        # ── Session management ───────────────────────────────────────
        if not session_id:
            session_id = await self._store.create_session(
                title=question[:80] + ("..." if len(question) > 80 else ""),
                user_id=user_id,
                project_id=project_id,
            )

        # Save the user message
        await self._store.save_message(session_id, "user", question)

        # ── Load conversation context ────────────────────────────────
        history = await self._store.get_history(session_id, limit=20)
        history = self._context_mgr.summarize_if_needed(history)
        memory_context = self._context_mgr.build_context(history[:-1])  # exclude current

        # ── Run debate ───────────────────────────────────────────────
        result: dict[str, Any] | None = None
        if self._debate_mgr:
            result = await self._debate_mgr.run_debate(
                question=question,
                memory_context=memory_context,
                file_data=file_data,
                file_name=file_name
            )
            answer = result["answer"]
            debug_info = {
                "rounds_run": result["rounds_run"],
                "agents_used": [a.name for a in self._agents],
                "bug_report": asdict(result["bug_report"]) if result["bug_report"] else None,
                "response_count": len(result["all_responses"]),
            }
        elif self._agents:
            # Fallback: single agent, no debate
            resp = await self._agents[0].generate(prompt=question)
            answer = resp.content if not resp.is_error else f"Error: {resp.error}"
            debug_info = {"mode": "single_agent", "agent": self._agents[0].name}
        else:
            answer = (
                "No AI agents are configured. Please add API keys to your .env file.\n"
                "See .env.example for the required variables."
            )
            debug_info = {"mode": "no_agents"}

        # ── Sanitise output ──────────────────────────────────────────
        answer = sanitize_output(answer)

        # ── Save assistant response ──────────────────────────────────
        await self._store.save_message(session_id, "assistant", answer, metadata=debug_info)

        # ── Save debate log ──────────────────────────────────────────
        if self._debate_mgr and result is not None and "all_responses" in result:
            bug_report_data: dict[str, Any] | None = debug_info.get("bug_report")  # type: ignore[assignment]
            rounds_run_val: int = debug_info.get("rounds_run", 1)  # type: ignore[assignment]
            await self._store.save_debate_log(
                session_id=session_id,
                question=question,
                responses=[
                    {"agent": r.agent_name, "content": r.content, "round": r.round_number}
                    for r in result["all_responses"]
                    if not r.is_error
                ],
                bug_report=bug_report_data,
                final_answer=answer,
                rounds_run=rounds_run_val,
            )

        return {
            "answer": answer,
            "session_id": session_id,
            "debug": debug_info,
        }

    async def get_sessions(self, user_id: str | None = None) -> list[dict[str, str]]:
        """List conversation sessions for a user."""
        return await self._store.list_sessions(user_id=user_id)

    async def get_history(self, session_id: str) -> list[dict[str, Any]]:
        """Get conversation history for a session."""
        return await self._store.get_history(session_id)

    async def get_session_owner(self, session_id: str) -> str | None:
        """Get the user who owns a session."""
        return await self._store.get_session_owner(session_id)

    async def clear_session(self, session_id: str) -> None:
        """Delete a session and all its data."""
        await self._store.delete_session(session_id)
