"""
Context manager — builds relevant context from conversation history
to feed into the debate, keeping within token limits.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Rough token estimate: 1 token ≈ 4 characters
_MAX_CONTEXT_CHARS = 8000  # ~2000 tokens of context


class ContextManager:
    """Manages context windows for agent conversations."""

    def __init__(self, max_context_chars: int = _MAX_CONTEXT_CHARS):
        self.max_context_chars = max_context_chars

    def build_context(self, history: list[dict[str, Any]]) -> str:
        """
        Build a context string from conversation history,
        taking the most recent messages that fit in the context window.

        Args:
            history: List of message dicts with 'role' and 'content'.

        Returns:
            A context string suitable for prepending to a prompt.
        """
        if not history:
            return ""

        # Work backwards from the most recent messages
        context_parts: list[str] = []
        total_chars = 0

        for msg in reversed(history):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            entry = f"[{role}]: {content}"

            if total_chars + len(entry) > self.max_context_chars:
                break

            context_parts.insert(0, entry)
            total_chars += len(entry)

        if not context_parts:
            return ""

        return (
            "=== Previous Conversation ===\n"
            + "\n\n".join(context_parts)
            + "\n=== End of Previous Conversation ===\n"
        )

    def summarize_if_needed(
        self,
        history: list[dict[str, Any]],
        threshold: int = 20,
    ) -> list[dict[str, Any]]:
        """
        If history exceeds the threshold, keep only the most recent
        messages plus a summary marker.

        This is a simple truncation strategy; a production system
        might use an LLM to generate summaries.
        """
        if len(history) <= threshold:
            return history

        kept = history[-threshold:]
        trimmed_count = len(history) - threshold

        summary_msg = {
            "role": "system",
            "content": f"[{trimmed_count} earlier messages summarised / trimmed]",
        }

        return [summary_msg] + kept
