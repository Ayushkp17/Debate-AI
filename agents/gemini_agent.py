"""
Google Gemini agent adapter.
"""

from __future__ import annotations
from typing import Any

import os, sys, io

# Suppress the google-generativeai stderr deprecation warning on import
_stderr = sys.stderr
sys.stderr = io.StringIO()
try:
    from google import generativeai as genai
    from google.generativeai.generative_models import GenerativeModel
    from google.generativeai.types import GenerationConfig
finally:
    sys.stderr = _stderr

from agents.base_agent import BaseAgent
from config.settings import get_settings


class GeminiAgent(BaseAgent):
    """Adapter for Google's Gemini models."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="Gemini",
            model=model or settings.gemini_model,
        )
        genai.configure(api_key=settings.google_api_key)  # type: ignore[reportPrivateImportUsage]
        self._model = GenerativeModel(self.model)

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        file_data: bytes | None = None,
        file_name: str | None = None,
    ) -> str:
        """Call the Gemini API (multimodal)."""
        generation_config = GenerationConfig(
            temperature=0.7,
            max_output_tokens=4096,
        )

        # Gemini uses system_instruction on the model
        if system_prompt:
            model = GenerativeModel(
                self.model,
                system_instruction=system_prompt,
            )
        else:
            model = self._model

        content: list[Any] = [prompt]
        if file_data:
            # Check if it's an image
            ext = (file_name or "").lower().split(".")[-1]
            if ext in ["png", "jpg", "jpeg", "webp"]:
                content.append({"mime_type": f"image/{ext if ext != 'jpg' else 'jpeg'}", "data": file_data})
            else:
                # Treat as text file
                try:
                    text_content = file_data.decode("utf-8")
                    content[0] = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                except UnicodeDecodeError:
                    content[0] = f"{prompt}\n\n[Attached binary file: {file_name}]"

        response = await model.generate_content_async(
            content,
            generation_config=generation_config,
        )

        return response.text
