"""
Consensus engine — synthesises a final answer from all debate-round responses.
"""

from __future__ import annotations

import logging
from agents.base_agent import AgentResponse

logger = logging.getLogger(__name__)


def build_consensus_prompt(
    question: str,
    all_responses: list[AgentResponse],
    bug_summary: str | None = None,
) -> str:
    """
    Build a prompt that asks a synthesiser to produce the best possible
    answer from all the debate rounds.
    """
    parts: list[str] = [
        "You are a senior AI synthesiser. Multiple expert AI agents have debated "
        "the following question across several rounds. Your job is to produce the "
        "single BEST possible answer by combining the strongest points from each.\n",
        f"## Original Question\n{question}\n",
        "## Agent Responses (all rounds)\n",
    ]

    # Group by round
    rounds: dict[int, list[AgentResponse]] = {}
    for r in all_responses:
        rounds.setdefault(r.round_number, []).append(r)

    for rnd in sorted(rounds.keys()):
        parts.append(f"### Round {rnd + 1}")
        for resp in rounds[rnd]:
            if not resp.is_error:
                parts.append(f"**{resp.agent_name}:**\n{resp.content}\n")

    if bug_summary:
        parts.append(f"## Bug / Issue Report from Codex\n{bug_summary}\n")
        parts.append(
            "Make sure the final answer addresses all issues raised above.\n"
        )

    parts.append(
        "\n## Instructions\n"
        "Produce the single best, comprehensive answer. Include:\n"
        "- The most accurate information from all agents\n"
        "- Resolution of any disagreements (explain which view is correct and why)\n"
        "- Any code should be correct, tested reasoning\n"
        "- A confidence score (0-100%) for the overall answer\n"
    )

    return "\n".join(parts)
