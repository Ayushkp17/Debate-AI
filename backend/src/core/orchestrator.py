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
from agents.groq_agent import GroqAgent
from agents.base_agent import AgentResponse, BaseAgent
from core.debate_manager import DebateManager
from memory.conversation_store import ConversationStore
from memory.context_manager import ContextManager
from security.sanitizer import sanitize_input, sanitize_output
from config.settings import get_settings

logger = logging.getLogger(__name__)


def _collect_agent_errors(
    responses: list[AgentResponse], user_keys: dict[str, str]
) -> dict[str, str]:
    errors: dict[str, str] = {}
    for response in responses:
        if response.is_error and response.error:
            message = response.error
            for api_key in user_keys.values():
                if api_key:
                    message = message.replace(api_key, "[redacted]")
            errors[response.agent_name] = message[:500]
    return errors


def _provider_failure_answer(
    responses: list[AgentResponse], user_keys: dict[str, str]
) -> tuple[str | None, dict[str, str]]:
    errors = _collect_agent_errors(responses, user_keys)
    if any(not response.is_error and response.content.strip() for response in responses):
        return None, errors
    if errors:
        return "No provider returned an answer. See provider error details below.", errors
    return (
        "No provider returned an answer. Check that the selected provider key "
        "is valid and try again.",
        errors,
    )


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

        # Always initialize all agent classes
        self._agents = [
            GeminiAgent(),
            ChatGPTAgent(),
            ClaudeAgent(),
            GroqAgent(),
        ]
        self._codex = CodexAgent()

        # Assemble debate manager
        self._debate_mgr = DebateManager(
            agents=self._agents,
            codex=self._codex,
            synthesiser=self._agents[0], # Gemini as default synthesiser
        )

        self._initialized = True
        logger.info("Orchestrator ready with all agent types registered.")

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
        image_base64: str | None = None,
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

        # Save the user message with attachment metadata if present
        user_metadata = {}
        if file_name:
            user_metadata["attachment"] = {
                "name": file_name,
                "type": "file"
            }
        await self._store.save_message(session_id, "user", question, metadata=user_metadata)

        # ── Load conversation context ────────────────────────────────
        history = await self._store.get_history(session_id, limit=20)
        history = self._context_mgr.summarize_if_needed(history)
        memory_context = self._context_mgr.build_context(history[:-1])  # exclude current

        # ── Setup User Keys and Active Agents ────────────────────────
        active_agents = []
        user_keys: dict[str, str] = {}
        
        # Fetch user keys if user_id is provided
        if user_id:
            user_keys = await self._store.get_user_keys(user_id)
            
            # Determine which agents have keys (either user-provided or system-default)
            for agent in self._agents:
                 user_key = user_keys.get(agent.name.lower())
                 if user_key:
                     logger.info(f"Using USER key for {agent.name}")
                     active_agents.append(agent)
                 else:
                     logger.info(f"No user key for {agent.name} - agent will be inactive")
        
        # If no user keys were found, active_agents will be empty

        # ── Run debate ───────────────────────────────────────────────
        result: dict[str, Any] | None = None
        if self._debate_mgr:
            result = await self._debate_mgr.run_debate(
                question=question,
                memory_context=memory_context,
                image_base64=image_base64,
                file_name=file_name,
                override_agents=active_agents,
                user_keys=user_keys
            )
            answer = result["answer"]
            responses: list[AgentResponse] = result["all_responses"]
            failure_answer, agent_errors = _provider_failure_answer(responses, user_keys)
            if failure_answer:
                answer = failure_answer
            debug_info = {
                "rounds_run": result["rounds_run"],
                "agents_used": [a.name for a in active_agents] if active_agents else ["System Default (No User Keys)"],
                "bug_report": asdict(result["bug_report"]) if result["bug_report"] else None,
                "response_count": len(result["all_responses"]),
                "agent_errors": agent_errors,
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
            try:
                bug_report_data: dict[str, Any] | None = debug_info.get("bug_report")
                rounds_run_val: int = debug_info.get("rounds_run", 1)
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
            except Exception as e:
                # Log but don't fail the entire request — the answer is more important
                logger.error(f"Failed to save debate log: {e}", exc_info=True)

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
