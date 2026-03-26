"""
Groq agent adapter using OpenAI-compatible API.
"""

from __future__ import annotations
from typing import Any

from openai import AsyncOpenAI

from agents.base_agent import BaseAgent
from config.settings import get_settings


class GroqAgent(BaseAgent):
    """Adapter for Groq's models via OpenAI-compatible API."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="Groq",
            model=model or settings.groq_model,
        )
        # Groq is OpenAI compatible
        self._client = AsyncOpenAI(
            api_key=settings.groq_api_key or "temporary-placeholder",
            base_url="https://api.groq.com/openai/v1"
        )

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call the Groq API."""
        messages: list[Any] = []

        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        else:
            messages.append({
                "role": "system",
                "content": (
                    "You are Groq, an expert AI assistant participating in "
                    "a multi-agent debate. Provide extremely fast and well-reasoned responses."
                ),
            })

        user_content = prompt
        if image_base64:
            import base64
            ext = (file_name or "").lower().split(".")[-1].strip()
            self._logger.info(f"[{self.name}] Image/File received: '{file_name}', Ext: '{ext}'")
            
            # Groq's multimodal support might be limited or different, 
            # for now we handle text-based attachments as text.
            try:
                file_data = base64.b64decode(image_base64)
                text_content = file_data.decode("utf-8")
                user_content = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                self._logger.info(f"[{self.name}] Successfully decoded as text.")
            except (UnicodeDecodeError, Exception):
                self._logger.info(f"[{self.name}] Could not decode as text, using binary fallback.")
                user_content = f"{prompt}\n\n[Attached binary file: {file_name}]"
        
        messages.append({"role": "user", "content": user_content})

        # Use per-request client if api_key is provided, else fallback to initialized client
        client = self._client
        if api_key:
            client = AsyncOpenAI(
                api_key=api_key,
                base_url="https://api.groq.com/openai/v1"
            )
        
        response = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.7,
            max_tokens=4096,
        )

        return response.choices[0].message.content or ""

    def set_api_key(self, api_key: str) -> None:
        """Update the Groq API key."""
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1"
        )
