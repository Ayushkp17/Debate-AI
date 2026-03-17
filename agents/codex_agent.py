"""
Codex (GPT-4o) bug-checking agent adapter.

Uses OpenAI's GPT-4o with a specialised code-review system prompt
to check responses for bugs, logical errors, and factual issues.
"""

from __future__ import annotations

import json

from openai import AsyncOpenAI

from agents.base_agent import BaseAgent, BugReport
from config.settings import get_settings

_CODEX_SYSTEM_PROMPT = """\
You are Codex, a specialised AI reviewer. Your job is to carefully review
the consolidated response from a multi-agent debate and check for:

1. **Factual errors** — incorrect claims, wrong data, or outdated information.
2. **Logical flaws** — contradictions, faulty reasoning, or unsupported conclusions.
3. **Code bugs** — if code is present, check for syntax errors, runtime issues,
   security vulnerabilities, or bad practices.
4. **Completeness** — important aspects that were missed or glossed over.
5. **Consistency** — conflicting statements within the response.

Respond ONLY with valid JSON in this exact format:
{
    "has_bugs": true/false,
    "severity": "none" | "low" | "medium" | "high" | "critical",
    "bugs": [
        {
            "type": "factual_error|logic_flaw|code_bug|incompleteness|inconsistency",
            "description": "description of the issue",
            "location": "where in the response the issue occurs"
        }
    ],
    "suggestions": ["suggestion 1", "suggestion 2"],
    "summary": "Brief overall assessment"
}
"""


class CodexAgent(BaseAgent):
    """Bug-checking agent using GPT-4o with a code-review system prompt."""

    def __init__(self, model: str | None = None):
        settings = get_settings()
        super().__init__(
            name="Codex",
            model=model or settings.codex_model,
        )
        self._client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def review(
        self,
        question: str,
        answer: str,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> BugReport:
        """Analyze code for potential bugs using a targeted prompt."""
        review_prompt = (
            f"Review the following code for bugs, security issues, and performance bottlenecks:\n\n"
            f"Question/Context: {question}\n\n"
            f"Proposed Answer: {answer}\n\n"
        )
        if file_name:
            review_prompt += f"[Context File: {file_name}]\n"

        raw_response = await self._call_api(
            review_prompt,
            system_prompt=_CODEX_SYSTEM_PROMPT,
            image_base64=image_base64,
            file_name=file_name,
            api_key=api_key
        )

        try:
            data = json.loads(raw_response)
            return BugReport(
                has_bugs=data.get("has_bugs", False),
                bugs=data.get("bugs", []),
                severity=data.get("severity", "none"),
                summary=data.get("summary", ""),
                suggestions=data.get("suggestions", []),
            )
        except Exception as e:
            return BugReport(
                has_bugs=False,
                summary=f"Could not parse review response: {str(e)}",
            )

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        """Call OpenAI API with the Codex system prompt."""
        user_content = prompt
        if image_base64:
            import base64
            ext = (file_name or "").lower().split(".")[-1].strip()
            self._logger.info(f"[{self.name}] Image/File received: '{file_name}', Ext: '{ext}'")
            
            if ext in ["png", "jpg", "jpeg", "webp"]:
                self._logger.info(f"[{self.name}] Using vision block for image/{ext}")
                user_content = [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/{ext if ext != 'jpg' else 'jpeg'};base64,{image_base64}"},
                    },
                ]
            else:
                self._logger.info(f"[{self.name}] Extension '{ext}' not in vision list, using fallback.")
                try:
                    text_content = base64.b64decode(image_base64).decode("utf-8")
                    user_content = f"{prompt}\n\n[Attached File: {file_name}]\n{text_content}"
                except (UnicodeDecodeError, Exception):
                    user_content = f"{prompt}\n\n[Attached binary file: {file_name}]"

        # Use per-request client if api_key is provided
        client = self._client
        if api_key:
            client = AsyncOpenAI(api_key=api_key)

        response = await client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt or _CODEX_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.2,  # low temp for precise review
            max_tokens=2048,
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or "{}"

    def set_api_key(self, api_key: str) -> None:
        """Update the OpenAI API key."""
        self._client = AsyncOpenAI(api_key=api_key)

    async def review(
        self,
        content: str,
        original_question: str = "",
        api_key: str | None = None
    ) -> BugReport:
        """
        Review content for bugs and issues.

        Args:
            content: The consolidated debate response to review.
            original_question: The original user question for context.

        Returns:
            A structured BugReport.
        """
        prompt = (
            f"Original question: {original_question}\n\n"
            f"Response to review:\n{content}"
        )

        response = await self.generate(
            prompt=prompt,
            system_prompt=_CODEX_SYSTEM_PROMPT,
            api_key=api_key
        )

        if response.is_error:
            return BugReport(
                has_bugs=False,
                summary=f"Review failed: {response.error}",
            )

        try:
            data = json.loads(response.content)
            return BugReport(
                has_bugs=data.get("has_bugs", False),
                bugs=data.get("bugs", []),
                severity=data.get("severity", "none"),
                summary=data.get("summary", ""),
                suggestions=data.get("suggestions", []),
            )
        except json.JSONDecodeError:
            return BugReport(
                has_bugs=False,
                summary="Could not parse review response as JSON.",
            )
