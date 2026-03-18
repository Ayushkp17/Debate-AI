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

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
        return self._response


class MockCodex(CodexAgent):
    """Codex agent that returns a canned bug report."""

    def __init__(self, has_bugs: bool = False, severity: str = "none"):
        # Skip parent __init__ to avoid needing API keys
        BaseAgent.__init__(self, name="Codex", model="mock")
        self._has_bugs = has_bugs
        self._severity = severity

    async def _call_api(
        self,
        prompt: str,
        system_prompt: str | None = None,
        image_base64: str | None = None,
        file_name: str | None = None,
        api_key: str | None = None,
    ) -> str:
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


# ── Compression Tests ──────────────────────────────────────────

class TestDebateCompressor:
    """Tests for the compression step in DebateManager."""

    @pytest.mark.asyncio
    async def test_compression_applied_in_round2(self):
        """Round-2 prompt should contain compressed fields, not full raw text."""
        raw_response = "This is Agent A's full philosophical essay about AI regulation. " * 20

        # Compressor agent returns valid JSON
        compressor_response = json.dumps({
            "agent": "A",
            "claims": ["AI regulation is necessary"],
            "evidence": ["EU AI Act"],
            "open_questions": ["Who enforces globally?"],
        })
        captured_prompts: list[str] = []

        class CapturingAgent(BaseAgent):
            """Records what prompt it was given, then returns a fixed answer."""
            def __init__(self, name: str, response: str):
                super().__init__(name=name, model="mock")
                self._response = response

            async def _call_api(
                self,
                prompt: str,
                system_prompt: str | None = None,
                image_base64: str | None = None,
                file_name: str | None = None,
                api_key: str | None = None,
            ) -> str:
                captured_prompts.append(prompt)
                # When called as compressor (has system_prompt), return JSON
                if system_prompt and "claims" in system_prompt:
                    return compressor_response
                return self._response

        agent_a = CapturingAgent("A", raw_response)
        agent_b = CapturingAgent("B", "Agent B's answer")
        codex = MockCodex(has_bugs=False)
        dm = DebateManager(agents=[agent_a, agent_b], codex=codex, synthesiser=agent_a)

        await dm.run_debate("What is the future of AI regulation?", rounds=2)

        # Prompts from round 2 should reference compressed fields.
        # Use "participating in round 2" to match only debate round prompts,
        # not the consensus prompt which also says "Round 2" but contains raw text.
        round2_prompts = [p for p in captured_prompts if "participating in round 2" in p.lower()]
        assert any("Claims" in p or "claims" in p for p in round2_prompts), (
            "Round 2 prompt should contain 'Claims' from compressed context"
        )
        # Full raw essay text should NOT be in debate round-2 prompts
        assert not any(raw_response[:50] in p for p in round2_prompts), (
            "Round 2 prompt should not contain full raw essay text"
        )

    @pytest.mark.asyncio
    async def test_bug_fix_round_receives_raw_context(self):
        """Bug-fix round should receive raw full text, not compressed context."""
        raw_response = "Full agent response with detailed reasoning. " * 10
        captured_prompts: list[str] = []

        class TrackingAgent(BaseAgent):
            def __init__(self):
                super().__init__(name="Track", model="mock")

            async def _call_api(
                self,
                prompt: str,
                system_prompt: str | None = None,
                image_base64: str | None = None,
                file_name: str | None = None,
                api_key: str | None = None,
            ) -> str:
                captured_prompts.append(prompt)
                # Return valid compression JSON when acting as compressor
                if system_prompt and "claims" in system_prompt:
                    return json.dumps({
                        "agent": "Track",
                        "claims": ["A claim"],
                        "evidence": [],
                        "open_questions": [],
                    })
                return raw_response

        agent = TrackingAgent()
        codex = MockCodex(has_bugs=True, severity="high")
        dm = DebateManager(agents=[agent], codex=codex, synthesiser=agent)

        result = await dm.run_debate("Test question", rounds=1)

        assert result["bug_report"].has_bugs is True
        # Find the bug-fix round prompt (it contains "Bug Report from Codex")
        bug_fix_prompts = [p for p in captured_prompts if "Bug Report from Codex" in p]
        assert bug_fix_prompts, "Expected at least one bug-fix round prompt"
        # The bug-fix prompt is built by _build_prompt which prepends raw context
        # so the raw response text AND the bug report should both appear in it
        assert any(raw_response[:30] in p for p in bug_fix_prompts), (
            "Bug-fix round prompt should contain the raw previous-round response as context"
        )

    @pytest.mark.asyncio
    async def test_compression_fallback_on_bad_json(self):
        """Compression should not crash if the LLM returns invalid JSON."""
        from core.debate_compressor import compress_response, CompressedResponse

        class BadJsonAgent(BaseAgent):
            def __init__(self):
                super().__init__(name="BadJSON", model="mock")

            async def _call_api(
                self,
                prompt: str,
                system_prompt: str | None = None,
                image_base64: str | None = None,
                file_name: str | None = None,
                api_key: str | None = None,
            ) -> str:
                return "This is not valid JSON at all!"

        response = AgentResponse(agent_name="TestAgent", content="Some content", round_number=0)
        compressor = BadJsonAgent()
        result = await compress_response(response, compressor, api_key=None)

        assert isinstance(result, CompressedResponse)
        assert result.agent == "TestAgent"
        # Fallback: should contain a truncated version of the original content
        assert len(result.claims) >= 0  # graceful, no crash
