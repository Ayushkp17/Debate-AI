"""
Abstract base class for all AI agent adapters.
"""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from core.debate_compressor import CompressedResponse

logger = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    """Structured response from an AI agent."""
    agent_name: str
    content: str
    round_number: int = 0
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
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
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Make the actual API call. Subclasses implement this."""
        ...

    async def generate(
        self,
        prompt: str,
        context: list[AgentResponse] | None = None,
        round_number: int = 0,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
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
                        image_base64=image_base64,
                        file_name=file_name,
                        api_key=api_key,
                    ),
                    timeout=self.timeout,
                )
                return AgentResponse(
                    agent_name=self.name,
                    content=content,
                    round_number=round_number,
                )
            except (asyncio.TimeoutError, Exception) as e:
                err_msg = str(e)
                # Check for permanent errors (Auth/Invalid Key/Quota)
                is_permanent = any(x in err_msg.lower() for x in [
                    "400", "401", "404", "429", "unauthorized", "api key not valid",
                    "invalid_api_key", "model_not_found", "quota", "limit exceeded"
                ])
                
                self._logger.error(f"[{self.name}] Error on attempt {attempt}: {e} (Permanent={is_permanent})", exc_info=not is_permanent)
                
                if attempt == self.max_retries or is_permanent:
                    return AgentResponse(
                        agent_name=self.name,
                        content="",
                        error=err_msg,
                        round_number=round_number,
                    )
                
                # Exponential backoff
                await asyncio.sleep(2**attempt)

        # Should not reach here, but just in case
        return AgentResponse(
            agent_name=self.name, content="", round_number=round_number,
            error="Unexpected failure",
        )

    def _build_prompt(
        self,
        question: str,
        context: "list[AgentResponse] | list[CompressedResponse] | None",
        round_number: int,
    ) -> str:
        """Build a debate-aware prompt that includes other agents' responses.

        Accepts either raw AgentResponse objects (round 0, bug-fix round) or
        CompressedResponse objects (rounds 1+) for context.
        """
        from core.debate_compressor import CompressedResponse, format_compressed_context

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
            )

            # Check if we have compressed or raw context
            if isinstance(context[0], CompressedResponse):
                # Compressed path: used for normal inter-round handoffs (round 1+)
                compressed_text = format_compressed_context(context)  # type: ignore[arg-type]
                parts.append(compressed_text)
            else:
                # Raw path: used for bug-fix rounds
                parts.append("Here are the other agents' responses from the previous round:\n")
                for resp in context:
                    raw_resp: AgentResponse = resp  # type: ignore[assignment]
                    if not raw_resp.is_error:
                        parts.append(f"--- {raw_resp.agent_name} ---\n{raw_resp.content}\n")

            parts.append(
                f"\nConsidering the above responses, provide your refined answer. "
                f"You may agree with good points, challenge incorrect claims, "
                f"or add missing perspectives. Be thorough and constructive."
            )

        return "\n".join(parts)

    def set_api_key(self, api_key: str) -> None:
        """This method is no longer used. API keys should be provided per request."""

    @staticmethod
    def require_api_key(api_key: str | None) -> str:
        """Require a key supplied for this request; never fall back to environment keys."""
        if not api_key or not api_key.strip():
            raise ValueError("A user-provided API key is required for this model.")
        return api_key.strip()

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r} model={self.model!r}>"
