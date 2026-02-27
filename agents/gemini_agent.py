"""
Google Gemini agent adapter.
"""

from __future__ import annotations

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

    async def _call_api(self, prompt: str, system_prompt: str | None = None) -> str:
        """Call the Gemini API."""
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

        response = await model.generate_content_async(
            prompt,
            generation_config=generation_config,
        )

        return response.text
