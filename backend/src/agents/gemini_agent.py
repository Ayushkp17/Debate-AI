"""
Google Gemini agent adapter.
"""

from __future__ import annotations
import asyncio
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

_gemini_request_lock = asyncio.Lock()


class GeminiAgent(BaseAgent):
    """Adapter for Google's Gemini models."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="Gemini",
            model=model or settings.gemini_model,
        )

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call the Gemini API (multimodal)."""
        user_api_key = self.require_api_key(api_key)
        generation_config = GenerationConfig(
            temperature=0.7,
            max_output_tokens=4096,
        )

        content: list[Any] = [prompt]
        if image_base64:
            import base64
            file_data = base64.b64decode(image_base64)
            ext = (file_name or "").lower().split(".")[-1].strip()
            self._logger.info(f"[{self.name}] Image/File received: '{file_name}', Ext: '{ext}'")
            
            if ext in ["png", "jpg", "jpeg", "webp"]:
                self._logger.info(f"[{self.name}] Processing as image/{ext}")
                content.append({"mime_type": f"image/{ext if ext != 'jpg' else 'jpeg'}", "data": file_data})
            elif ext == "pdf":
                self._logger.info(f"[{self.name}] Processing as PDF")
                content.append({"mime_type": "application/pdf", "data": file_data})
            else:
                self._logger.info(f"[{self.name}] Unrecognized extension '{ext}', attempting text decode fallback")
                # Treat as text file
                try:
                    text_content = file_data.decode("utf-8")
                    content[0] = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                except UnicodeDecodeError:
                    content[0] = f"{prompt}\n\n[Attached binary file: {file_name}]"

        async with _gemini_request_lock:
            genai.configure(api_key=user_api_key)  # type: ignore[reportPrivateImportUsage]
            model_instance = GenerativeModel(
                self.model,
                system_instruction=system_prompt if system_prompt else None,
            )
            response = await model_instance.generate_content_async(
                content,
                generation_config=generation_config,
            )

        try:
            # Check if there's any text content
            if response.candidates and response.candidates[0].content.parts:
                return response.text
            else:
                self._logger.warning(f"[{self.name}] No candidates returned or blocked by safety filters.")
                return "[Response blocked or empty]"
        except Exception as e:
            self._logger.error(f"[{self.name}] Error accessing response.text: {e}")
            return f"[Error: {str(e)}]"

