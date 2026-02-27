"""
OpenAI ChatGPT agent adapter.
"""

from __future__ import annotations

from openai import AsyncOpenAI

from agents.base_agent import BaseAgent
from config.settings import get_settings


class ChatGPTAgent(BaseAgent):
    """Adapter for OpenAI's ChatGPT models."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="ChatGPT",
            model=model or settings.chatgpt_model,
        )
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def _call_api(self, prompt: str, system_prompt: str | None = None) -> str:
        """Call the OpenAI ChatCompletion API."""
        messages = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        else:
            messages.append({
                "role": "system",
                "content": (
                    "You are ChatGPT, an expert AI assistant participating in "
                    "a multi-agent debate. Provide thorough, well-reasoned responses."
                ),
            })

        messages.append({"role": "user", "content": prompt})

        response = await self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.7,
            max_tokens=4096,
        )

        return response.choices[0].message.content or ""
