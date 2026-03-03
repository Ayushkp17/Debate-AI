"""
APIFreeLLM agent adapter.

Uses the free APIFreeLLM service (https://apifreellm.com).
"""

from __future__ import annotations

import httpx

from agents.base_agent import BaseAgent
from config.settings import get_settings


class APIFreeLLMAgent(BaseAgent):
    """Adapter for the APIFreeLLM service."""

    API_URL = "https://apifreellm.com/api/v1/chat"

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="APIFreeLLM",
            model=model or settings.apifreellm_model,
            timeout=90.0,  # generous timeout for free tier
        )
        self._api_key = settings.apifreellm_api_key
        self._client = httpx.AsyncClient(timeout=90.0)

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        file_data: bytes | None = None,
        file_name: str | None = None,
    ) -> str:
        """Call the APIFreeLLM chat endpoint."""
        # Prepend system prompt to the message if provided
        full_message = prompt
        if file_data:
            try:
                text_content = file_data.decode("utf-8")
                full_message = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
            except UnicodeDecodeError:
                full_message = f"{prompt}\n\n[Attached binary file: {file_name}]"

        if system_prompt:
            full_message = f"{system_prompt}\n\n{full_message}"

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        payload = {
            "message": full_message,
            "model": self.model,
        }

        response = await self._client.post(
            self.API_URL,
            headers=headers,
            json=payload,
        )
        response.raise_for_status()

        data = response.json()

        # Extract the reply — handle various response formats
        if isinstance(data, dict):
            # Try common response keys
            for key in ("response", "message", "content", "text", "reply", "result"):
                if key in data:
                    return str(data[key])
            # If none matched, return the whole thing as string
            return str(data)

        return str(data)
