"""
Debate state compressor.

After each normal debate round, each agent's full response is compressed
into a small JSON object containing only key claims, evidence, and open
questions. This compressed form is what subsequent debate rounds receive
as context, dramatically reducing token usage.

Compression is intentionally NOT applied to:
  - The bug-fix round (receives raw responses from the last normal round)
  - The final consensus/synthesis step (receives raw all_responses)
  - The answer returned to the user (always natural language)
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from agents.base_agent import AgentResponse, BaseAgent

logger = logging.getLogger(__name__)

# ── System prompt used for the compression call ───────────────────────────────

_COMPRESS_SYSTEM_PROMPT = """You are a precise debate summarizer.
Given an agent's debate response, extract ONLY the following into valid JSON.
Do NOT include any text outside the JSON object.

Output format (strict):
{
  "agent": "<agent name>",
  "claims": ["<claim 1>", "<claim 2>"],
  "evidence": ["<source or fact 1>", "<source or fact 2>"],
  "open_questions": ["<question 1>", "<question 2>"]
}

Rules:
- claims: 2-4 core assertions made by the agent.
- evidence: 1-3 facts, sources, studies, or examples cited.
- open_questions: 0-2 unresolved points the agent explicitly raised.
- Keep each item under 15 words.
- If a category has nothing, use an empty list [].
- Output ONLY the JSON. No preamble, no explanation.
"""


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class CompressedResponse:
    """Compressed representation of one agent's debate turn."""
    agent: str
    claims: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)


# ── Core functions ────────────────────────────────────────────────────────────

async def compress_response(
    response: "AgentResponse",
    compressor_agent: "BaseAgent",
    api_key: str | None = None,
) -> CompressedResponse:
    """
    Compress a full AgentResponse into a CompressedResponse.

    Makes one LLM call using `compressor_agent` with a strict JSON system
    prompt. Falls back to a truncated raw summary if JSON parsing fails.

    Args:
        response:          The AgentResponse to compress.
        compressor_agent:  The agent to use for the compression call.
        api_key:           Optional API key for that agent.

    Returns:
        CompressedResponse with extracted claims/evidence/open_questions.
    """
    if response.is_error or not response.content.strip():
        return CompressedResponse(agent=response.agent_name)

    compress_prompt = (
        f"Agent name: {response.agent_name}\n\n"
        f"Response to compress:\n{response.content}"
    )

    try:
        raw = await compressor_agent._call_api(
            prompt=compress_prompt,
            system_prompt=_COMPRESS_SYSTEM_PROMPT,
            api_key=api_key,
        )

        # Strip markdown code fences if the LLM wraps its output
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        data = json.loads(raw)
        return CompressedResponse(
            agent=response.agent_name,
            claims=data.get("claims", []),
            evidence=data.get("evidence", []),
            open_questions=data.get("open_questions", []),
        )

    except (json.JSONDecodeError, Exception) as exc:
        logger.warning(
            f"[Compressor] Failed to compress {response.agent_name}'s response "
            f"({type(exc).__name__}: {exc}). Using truncated fallback."
        )
        # Fallback: truncate to first 300 chars as a single claim
        snippet = response.content[:300].replace("\n", " ").strip()
        return CompressedResponse(
            agent=response.agent_name,
            claims=[snippet] if snippet else [],
        )


def format_compressed_context(compressed: list[CompressedResponse]) -> str:
    """
    Render a list of CompressedResponse objects into a compact, readable
    string suitable for inclusion in an agent's prompt.

    Example output:
        === Gemini ===
        Claims:
          • AI regulation is necessary
        Evidence:
          • EU AI Act
        Open Questions:
          • Who enforces globally?
    """
    if not compressed:
        return ""

    parts: list[str] = ["[Compressed summaries of previous round responses]", ""]
    for c in compressed:
        parts.append(f"=== {c.agent} ===")
        if c.claims:
            parts.append("Claims:")
            parts.extend(f"  • {claim}" for claim in c.claims)
        if c.evidence:
            parts.append("Evidence:")
            parts.extend(f"  • {ev}" for ev in c.evidence)
        if c.open_questions:
            parts.append("Open Questions:")
            parts.extend(f"  • {q}" for q in c.open_questions)
        parts.append("")

    return "\n".join(parts).rstrip()
