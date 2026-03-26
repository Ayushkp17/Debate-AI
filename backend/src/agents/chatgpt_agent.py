"""
OpenAI ChatGPT agent adapter.
"""

from __future__ import annotations
from typing import Any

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

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call the OpenAI ChatCompletion API."""
        messages: list[Any] = []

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

        user_content: list[dict[str, Any]] | str = prompt
        
        if image_base64:
            from core.orchestrator import logger
            ext = (file_name or "").lower().split(".")[-1].strip()
            logger.info(f"[{self.name}] Image data received. Ext extracted: '{ext}' for file: '{file_name}'")
            if ext in ["png", "jpg", "jpeg", "webp"]:
                logger.info(f"[{self.name}] Using vision block for image/{ext}")
                user_content = [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/{ext if ext != 'jpg' else 'jpeg'};base64,{image_base64}"},
                    },
                ]
            else:
                logger.info(f"[{self.name}] Extension '{ext}' not in vision list or unsupported, using text fallback.")
                import base64
                try:
                    file_data = base64.b64decode(image_base64)
                    text_content = file_data.decode("utf-8")
                    user_content = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                except (UnicodeDecodeError, Exception):
                    user_content = f"{prompt}\n\n[Attached binary file: {file_name}]"
        
        messages.append({"role": "user", "content": user_content})

        # Use per-request client if api_key is provided
        client = self._client
        if api_key:
            client = AsyncOpenAI(api_key=api_key)

        response = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.7,
            max_tokens=4096,
        )

        return response.choices[0].message.content or ""

    def set_api_key(self, api_key: str) -> None:
        """Update the OpenAI API key."""
        self._client = AsyncOpenAI(api_key=api_key)
