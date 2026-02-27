"""
Tests for the debate engine using mock agents.
"""

import asyncio
import json
import os
import pytest

os.environ.setdefault("ENCRYPTION_KEY", "test-debate-key")
os.environ.setdefault("DATABASE_PATH", "data/test_debate.db")

from agents.base_agent import AgentResponse, BaseAgent, BugReport
from agents.codex_agent import CodexAgent
from core.debate_manager import DebateManager
from core.consensus import build_consensus_prompt


# ── Mock agents ──────────────────────────────────────────────────────

class MockAgent(BaseAgent):
    """Agent that returns a canned response."""

    def __init__(self, name: str, response: str):
        super().__init__(name=name, model="mock")
        self._response = response

    async def _call_api(self, prompt: str, system_prompt: str | None = None) -> str:
        return self._response


class MockCodex(CodexAgent):
    """Codex agent that returns a canned bug report."""

    def __init__(self, has_bugs: bool = False, severity: str = "none"):
        # Skip parent __init__ to avoid needing API keys
        BaseAgent.__init__(self, name="Codex", model="mock")
        self._has_bugs = has_bugs
        self._severity = severity

    async def _call_api(self, prompt: str, system_prompt: str | None = None) -> str:
        return json.dumps({
            "has_bugs": self._has_bugs,
            "severity": self._severity,
            "bugs": [{"type": "test_bug", "description": "test issue"}] if self._has_bugs else [],
            "suggestions": ["fix it"] if self._has_bugs else [],
            "summary": "Test review",
        })

    async def review(self, content: str, original_question: str = "") -> BugReport:
        return BugReport(
            has_bugs=self._has_bugs,
            severity=self._severity,
            bugs=[{"type": "test_bug", "description": "test issue"}] if self._has_bugs else [],
            suggestions=["fix it"] if self._has_bugs else [],
            summary="Test review",
        )


# ── Tests ────────────────────────────────────────────────────────────

class TestDebateManager:
    @pytest.mark.asyncio
    async def test_basic_debate(self):
        agents = [
            MockAgent("Agent1", "Response from Agent 1"),
            MockAgent("Agent2", "Response from Agent 2"),
        ]
        codex = MockCodex(has_bugs=False)
        dm = DebateManager(agents=agents, codex=codex, synthesiser=agents[0])

        result = await dm.run_debate("What is 2+2?", rounds=1)

        assert "answer" in result
        assert result["rounds_run"] == 1
        assert len(result["all_responses"]) == 2

    @pytest.mark.asyncio
    async def test_multi_round_debate(self):
        agents = [
            MockAgent("A", "First opinion"),
            MockAgent("B", "Second opinion"),
            MockAgent("C", "Third opinion"),
        ]
        codex = MockCodex(has_bugs=False)
        dm = DebateManager(agents=agents, codex=codex, synthesiser=agents[0])

        result = await dm.run_debate("Complex question", rounds=2)

        # 3 agents × 2 rounds = 6 responses
        assert len(result["all_responses"]) == 6
        assert result["rounds_run"] == 2

    @pytest.mark.asyncio
    async def test_bug_fix_round_triggered(self):
        agents = [MockAgent("A", "buggy response")]
        codex = MockCodex(has_bugs=True, severity="high")
        dm = DebateManager(agents=agents, codex=codex, synthesiser=agents[0])

        result = await dm.run_debate("Buggy question", rounds=1)

        # 1 normal round + 1 bug-fix round = extra responses
        assert result["rounds_run"] == 2
        assert result["bug_report"].has_bugs is True

    @pytest.mark.asyncio
    async def test_low_severity_no_fix_round(self):
        agents = [MockAgent("A", "minor issue")]
        codex = MockCodex(has_bugs=True, severity="low")
        dm = DebateManager(agents=agents, codex=codex, synthesiser=agents[0])

        result = await dm.run_debate("Test", rounds=1)

        # Low severity should NOT trigger a fix round
        assert result["rounds_run"] == 1


class TestConsensus:
    def test_build_consensus_prompt(self):
        responses = [
            AgentResponse(agent_name="A", content="Answer A", round_number=0),
            AgentResponse(agent_name="B", content="Answer B", round_number=0),
        ]
        prompt = build_consensus_prompt("Test Q", responses)

        assert "Test Q" in prompt
        assert "Answer A" in prompt
        assert "Answer B" in prompt
        assert "Round 1" in prompt

    def test_consensus_with_bugs(self):
        responses = [
            AgentResponse(agent_name="A", content="Answer", round_number=0),
        ]
        prompt = build_consensus_prompt("Q", responses, bug_summary="Found an error")

        assert "Found an error" in prompt
        assert "Bug" in prompt
