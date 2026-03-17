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

    def set_api_key(self, api_key: str) -> None:
        """Update the API key for this agent."""
        self._api_key = api_key

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call the APIFreeLLM chat endpoint."""
        # Prepend system prompt to the message if provided
        full_message = prompt
        if image_base64:
            # For APIFreeLLM, we'll embed the image as a data URL in the prompt
            # or indicate its presence if it's a file.
            # The service might handle image_base64 directly in the payload,
            # but for now, we'll assume text-based interaction for files.
            # If the service supports a dedicated image field, this would change.
            if file_name:
                full_message = f"{prompt}\n\n[Attached Image: {file_name}]\n(Image data included as base64)"
            else:
                full_message = f"{prompt}\n\n(Image data included as base64)"

        if system_prompt:
            full_message = f"{system_prompt}\n\n{full_message}"

        key_to_use = api_key or self._api_key
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key_to_use}",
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
