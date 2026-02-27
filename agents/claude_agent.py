"""
Anthropic Claude agent adapter.
"""

from __future__ import annotations

import anthropic
from anthropic.types import TextBlock

from agents.base_agent import BaseAgent
from config.settings import get_settings


class ClaudeAgent(BaseAgent):
    """Adapter for Anthropic's Claude models."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="Claude",
            model=model or settings.claude_model,
        )
        self._client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)

    async def _call_api(self, prompt: str, system_prompt: str | None = None) -> str:
        """Call the Anthropic Messages API."""
        system = system_prompt or (
            "You are Claude, an expert AI assistant participating in "
            "a multi-agent debate. Provide thorough, well-reasoned, "
            "and nuanced responses."
        )

        response = await self._client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )

        # Extract text from content blocks
        text_parts: list[str] = []
        for block in response.content:
            if isinstance(block, TextBlock):
                text_parts.append(block.text)

        return "\n".join(text_parts)
