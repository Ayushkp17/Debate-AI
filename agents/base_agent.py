"""
Abstract base class for all AI agent adapters.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    """Structured response from an AI agent."""
    agent_name: str
    content: str
    round_number: int = 0
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def is_error(self) -> bool:
        return self.error is not None


@dataclass
class BugReport:
    """Structured bug report from the Codex agent."""
    has_bugs: bool
    bugs: list[dict[str, str]] = field(default_factory=list)
    severity: str = "none"  # none, low, medium, high, critical
    summary: str = ""
    suggestions: list[str] = field(default_factory=list)


class BaseAgent(ABC):
    """Abstract base class that all agent adapters must implement."""

    def __init__(self, name: str, model: str, max_retries: int = 2, timeout: float = 60.0):
        self.name = name
        self.model = model
        self.max_retries = max_retries
        self.timeout = timeout
        self._logger = logging.getLogger(f"agent.{name}")

    @abstractmethod
    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        file_data: bytes | None = None,
        file_name: str | None = None,
    ) -> str:
        """Make the actual API call. Subclasses implement this."""
        ...

    async def generate(
        self,
        prompt: str,
        context: list[AgentResponse] | None = None,
        round_number: int = 0,
        system_prompt: str | None = None,
        file_data: bytes | None = None,
        file_name: str | None = None,
    ) -> AgentResponse:
        """
        Generate a response with retry logic and timeout.

        Args:
            prompt: The user's question or debate prompt.
            context: Previous responses from other agents (for debate rounds).
            round_number: Current debate round number.
            system_prompt: Optional system-level instruction.

        Returns:
            AgentResponse with the generated content or error details.
        """
        # Build the full prompt with context
        full_prompt = self._build_prompt(prompt, context, round_number)

        for attempt in range(1, self.max_retries + 1):
            try:
                self._logger.info(f"[{self.name}] Round {round_number}, attempt {attempt}")
                content = await asyncio.wait_for(
                    self._call_api(
                        full_prompt,
                        system_prompt,
                        file_data=file_data,
                        file_name=file_name,
                    ),
                    timeout=self.timeout,
                )
                return AgentResponse(
                    agent_name=self.name,
                    content=content,
                    round_number=round_number,
                )
            except asyncio.TimeoutError:
                self._logger.warning(f"[{self.name}] Timeout on attempt {attempt}")
                if attempt == self.max_retries:
                    return AgentResponse(
                        agent_name=self.name,
                        content="",
                        round_number=round_number,
                        error=f"Timeout after {self.timeout}s ({attempt} attempts)",
                    )
            except Exception as e:
                self._logger.error(f"[{self.name}] Error on attempt {attempt}: {e}")
                if attempt == self.max_retries:
                    return AgentResponse(
                        agent_name=self.name,
                        content="",
                        round_number=round_number,
                        error=str(e),
                    )
                await asyncio.sleep(1.5 ** attempt)  # exponential backoff

        # Should not reach here, but just in case
        return AgentResponse(
            agent_name=self.name, content="", round_number=round_number,
            error="Unexpected failure",
        )

    def _build_prompt(
        self,
        question: str,
        context: list[AgentResponse] | None,
        round_number: int,
    ) -> str:
        """Build a debate-aware prompt that includes other agents' responses."""
        parts: list[str] = []

        if round_number == 0 or not context:
            parts.append(
                f"You are {self.name}, an expert AI assistant participating in "
                f"a multi-agent debate. Answer the following question thoughtfully "
                f"and comprehensively.\n\n"
                f"Question: {question}"
            )
        elif context:
            parts.append(
                f"You are {self.name}, participating in round {round_number + 1} "
                f"of a multi-agent debate.\n\n"
                f"Original question: {question}\n\n"
                f"Here are the other agents' responses from the previous round:\n"
            )
            for resp in context:
                if not resp.is_error:
                    parts.append(f"--- {resp.agent_name} ---\n{resp.content}\n")

            parts.append(
                f"\nConsidering the above responses, provide your refined answer. "
                f"You may agree with good points, challenge incorrect claims, "
                f"or add missing perspectives. Be thorough and constructive."
            )

        return "\n".join(parts)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r} model={self.model!r}>"
