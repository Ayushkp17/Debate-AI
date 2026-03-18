"""
Debate manager — runs multi-round debates across all agents,
sends results to Codex for review, and produces a consensus.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

from agents.base_agent import AgentResponse, BaseAgent, BugReport
from agents.codex_agent import CodexAgent
from core.consensus import build_consensus_prompt
from core.debate_compressor import CompressedResponse, compress_response
from config.settings import get_settings

logger = logging.getLogger(__name__)


class DebateManager:
    """
    Orchestrates multi-round debates between AI agents.

    Flow:
        1.  All agents respond to the question concurrently.
        2.  Each agent sees the others' responses and refines.
        3.  Repeat for N rounds.
        4.  Codex reviews the consolidated answer.
        5.  If bugs found → one refinement round with bug report.
        6.  Final consensus is returned.
    """

    def __init__(
        self,
        agents: Sequence[BaseAgent],
        codex: CodexAgent | None = None,
        synthesiser: BaseAgent | None = None,
    ):
        self.agents = agents
        self.codex = codex
        # Use the first agent as the synthesiser if none specified
        self.synthesiser = synthesiser or (agents[0] if agents else None)
        self._settings = get_settings()

    async def run_debate(
        self,
        question: str,
        memory_context: str = "",
        rounds: int | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        override_agents: Sequence[BaseAgent] | None = None,
        user_keys: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """
        Run a full debate cycle.

        Returns a dict with:
            answer:        The final consensus answer.
            all_responses: Every AgentResponse from every round.
            bug_report:    The Codex BugReport (or None).
            rounds_run:    Number of debate rounds executed.
        """
        num_rounds = rounds or self._settings.debate_rounds
        all_responses: list[AgentResponse] = []
        
        # Use provided agents or the full list
        agents_to_use = override_agents if override_agents is not None else self.agents
        if not agents_to_use:
             return {
                "answer": "No AI agents are configured for this session. Please set your API keys.",
                "all_responses": [],
                "bug_report": None,
                "rounds_run": 0,
            }

        # Prepend memory context to the question if available
        full_question = question
        if memory_context:
            full_question = (
                f"[Previous conversation context]\n{memory_context}\n\n"
                f"[Current question]\n{question}"
            )

        # ── Debate rounds ────────────────────────────────────────────
        prev_round_responses: list[AgentResponse] = []        # always raw
        prev_round_compressed: list[CompressedResponse] = []  # for rounds 1+

        for round_num in range(num_rounds):
            logger.info(f"═══ Debate Round {round_num + 1}/{num_rounds} ═══")

            # Round 0 gets no context; rounds 1+ get compressed context
            context_for_round: list[AgentResponse] | list[CompressedResponse] | None
            if round_num == 0:
                context_for_round = None
            else:
                context_for_round = prev_round_compressed or prev_round_responses

            # All agents respond concurrently
            tasks = [
                agent.generate(
                    prompt=full_question,
                    context=context_for_round,
                    round_number=round_num,
                    image_base64=image_base64,
                    file_name=file_name,
                    api_key=user_keys.get(agent.name.lower()) if user_keys else None,
                )
                for agent in agents_to_use
            ]

            round_responses = await asyncio.gather(*tasks)
            all_responses.extend(round_responses)
            prev_round_responses = list(round_responses)  # keep raw for bug-fix round

            # Log results
            for resp in round_responses:
                status = "✓" if not resp.is_error else f"✗ {resp.error}"
                logger.info(f"  [{resp.agent_name}] {status}")

            # Compress after this round so next round gets compact context
            # (only compresses successful responses)
            compressor_agent = self.synthesiser or agents_to_use[0]
            compressor_key = (
                user_keys.get(compressor_agent.name.lower()) if user_keys else None
            )
            successful_responses = [r for r in round_responses if not r.is_error]
            if successful_responses:
                logger.info(
                    f"[DebateManager] Compressing round {round_num} responses "
                    f"→ context for round {round_num + 1}"
                )
                compress_tasks = [
                    compress_response(r, compressor_agent, compressor_key)
                    for r in successful_responses
                ]
                prev_round_compressed = list(await asyncio.gather(*compress_tasks))
            else:
                prev_round_compressed = []

        # ── Codex bug check (skip if Codex unavailable) ──────────────────
        preliminary = self._build_preliminary_answer(all_responses)
        bug_report: BugReport | None = None

        if self.codex:
            # Use the specific 'debugger' key for bug checking
            codex_key = user_keys.get("debugger") if user_keys else None
            
            if codex_key:
                logger.info("Requesting Codex review...")
                bug_report = await self.codex.review(
                    preliminary, 
                    question,
                    api_key=codex_key
                )

                logger.info(
                    f"═══ Codex Review: bugs={bug_report.has_bugs}, "
                    f"severity={bug_report.severity} ═══"
                )
            else:
                logger.info("═══ No debugger key provided — skipping bug review ═══")
                bug_report = BugReport(has_bugs=False, severity="low", summary="No key", bugs=[], suggestions=[])

            # ── Bug-fix round (if needed) ────────────────────────────────
            if bug_report.has_bugs and bug_report.severity in ("medium", "high", "critical"):
                logger.info("═══ Running bug-fix round ═══")
                logger.info(
                    f"[DebateManager] Bug-fix round: using raw responses "
                    f"({sum(len(r.content) for r in prev_round_responses)} chars total)"
                )
                bug_context = self._format_bug_report(bug_report)

                fix_tasks = [
                    agent.generate(
                        prompt=(
                            f"{full_question}\n\n"
                            f"## Bug Report from Codex\n{bug_context}\n\n"
                            f"Please fix the issues identified above in your response."
                        ),
                        # Bug-fix round always receives raw responses, never compressed
                        context=prev_round_responses,
                        round_number=num_rounds,
                        image_base64=image_base64,
                        file_name=file_name,
                        api_key=user_keys.get(agent.name.lower()) if user_keys else None,
                    )
                    for agent in agents_to_use
                ]

                fix_responses = await asyncio.gather(*fix_tasks)
                all_responses.extend(fix_responses)
                prev_round_responses = list(fix_responses)
                num_rounds += 1
            else:
                logger.info("═══ Codex unavailable — skipping bug review ═══")
                bug_report = BugReport(has_bugs=False, severity="low", summary="Not configured", bugs=[], suggestions=[])

        # ── Final consensus ──────────────────────────────────────────
        answer = ""

        # Use the first SUCCESSFUL agent from the last round as synthesiser
        last_round_successful = [
            agent for agent in agents_to_use 
            if any(r.agent_name == agent.name and not r.is_error for r in all_responses)
        ]
        
        synthesiser = last_round_successful[0] if last_round_successful else (agents_to_use[0] if agents_to_use else None)
        
        if synthesiser:
            logger.info(f"Using {synthesiser.name} as synthesiser (Success in debate: {synthesiser in last_round_successful})")
            consensus_prompt = build_consensus_prompt(
                question=question,
                all_responses=all_responses,
                bug_summary=bug_report.summary if bug_report and bug_report.has_bugs else None,
            )
            final = await synthesiser.generate(
                prompt=consensus_prompt,
                round_number=-1,
                image_base64=image_base64,
                file_name=file_name,
                api_key=user_keys.get(synthesiser.name.lower()) if user_keys else None,
            )
            if not final.is_error and final.content.strip():
                answer = final.content

        # Fallback 1: use the preliminary (combined) answer
        if not answer.strip():
            answer = preliminary
            logger.info("Synthesis empty — using preliminary answer")

        # Fallback 2: use the best individual agent response
        if not answer.strip():
            successful = [r for r in all_responses if not r.is_error and r.content.strip()]
            if successful:
                # Pick the longest successful response (likely most thorough)
                best = max(successful, key=lambda r: len(r.content))
                answer = best.content
                logger.info(f"Preliminary empty — using best response from {best.agent_name}")

        # Fallback 3: hard error message
        if not answer.strip():
            answer = (
                "All agents failed to produce a response. "
                "Please check your API keys and try again."
            )

        return {
            "answer": answer,
            "all_responses": all_responses,
            "bug_report": bug_report,
            "rounds_run": num_rounds,
        }

    # ── Helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _build_preliminary_answer(responses: list[AgentResponse]) -> str:
        """Combine the latest round's responses into a single text for review."""
        if not responses:
            return ""
        max_round = max(r.round_number for r in responses)
        latest = [r for r in responses if r.round_number == max_round and not r.is_error]
        parts = [f"[{r.agent_name}]\n{r.content}" for r in latest]
        return "\n\n---\n\n".join(parts)

    @staticmethod
    def _format_bug_report(report: BugReport) -> str:
        """Format a BugReport into human-readable text."""
        lines = [f"Severity: {report.severity}", f"Summary: {report.summary}", ""]
        for i, bug in enumerate(report.bugs, 1):
            lines.append(f"{i}. [{bug.get('type', 'unknown')}] {bug.get('description', '')}")
            if bug.get("location"):
                lines.append(f"   Location: {bug['location']}")
        if report.suggestions:
            lines.append("\nSuggestions:")
            for s in report.suggestions:
                lines.append(f"  • {s}")
        return "\n".join(lines)
