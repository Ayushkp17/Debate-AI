"""
Anthropic Claude agent adapter.
"""

from __future__ import annotations
from typing import Any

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

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call the Anthropic Messages API."""
        system = system_prompt or (
            "You are Claude, an expert AI assistant participating in "
            "a multi-agent debate. Provide thorough, well-reasoned, "
            "and nuanced responses."
        )

        user_content: list[dict[str, Any]] | str = prompt
        
        if image_base64:
            ext = (file_name or "").lower().split(".")[-1].strip()
            self._logger.info(f"[{self.name}] Image/File received: '{file_name}', Ext: '{ext}'")
            
            if ext in ["png", "jpg", "jpeg", "webp"]:
                self._logger.info(f"[{self.name}] Using vision block for image/{ext}")
                user_content = [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": f"image/{ext if ext != 'jpg' else 'jpeg'}",
                            "data": image_base64,
                        },
                    },
                    {"type": "text", "text": prompt},
                ]
            elif ext == "pdf":
                self._logger.info(f"[{self.name}] Using PDF block")
                user_content = [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": image_base64,
                        },
                    },
                    {"type": "text", "text": prompt},
                ]
            else:
                self._logger.info(f"[{self.name}] Unrecognized extension '{ext}', using fallback.")
                import base64
                try:
                    file_data = base64.b64decode(image_base64)
                    text_content = file_data.decode("utf-8")
                    user_content = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                except (UnicodeDecodeError, Exception):
                    user_content = f"{prompt}\n\n[Attached binary file: {file_name}]"

        # Use per-request client if api_key is provided
        client = self._client
        if api_key:
            client = anthropic.AsyncAnthropic(api_key=api_key)

        response = await client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user_content}],
            temperature=0.7,
        )

        # Extract text from content blocks
        text_parts: list[str] = []
        for block in response.content:
            if isinstance(block, TextBlock):
                text_parts.append(block.text)

        return "\n".join(text_parts)

    def set_api_key(self, api_key: str) -> None:
        """Update the Anthropic API key."""
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
