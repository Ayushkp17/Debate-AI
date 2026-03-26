"""
CLI entry point — interactive REPL for the multi-agent debate system.

Run:
    python main.py
"""

from __future__ import annotations

import asyncio
import logging
import sys
import warnings
from pathlib import Path

# ── Suppress noisy output BEFORE importing agents ────────────────────
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)

logging.basicConfig(
    level=logging.CRITICAL,
    format="%(asctime)s │ %(name)-20s │ %(message)s",
    datefmt="%H:%M:%S",
)

# Suppress ALL noisy loggers (third-party + agent-level)
for _noisy in (
    "httpx", "httpcore", "urllib3", "openai", "anthropic",
    "google", "google.generativeai", "google.auth", "google.api_core",
    "grpc", "h2", "hpack", "agent", "agent.Gemini", "agent.ChatGPT",
    "agent.Claude", "agent.Codex", "agent.APIFreeLLM", "core.debate_manager",
):
    logging.getLogger(_noisy).setLevel(logging.CRITICAL)

# Keep our own orchestrator at INFO so we see key status messages
logging.getLogger("core.orchestrator").setLevel(logging.INFO)

# ── Now import project modules ───────────────────────────────────────

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.orchestrator import Orchestrator

logger = logging.getLogger("main")


# ── Colours (ANSI) ───────────────────────────────────────────────────

class C:
    HEADER  = "\033[95m"
    BLUE    = "\033[94m"
    CYAN    = "\033[96m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RESET   = "\033[0m"


BANNER = f"""
{C.CYAN}{C.BOLD}╔══════════════════════════════════════════════════════════════╗
║         🤖  Multi-Agent AI Debate System  🤖                ║
║                                                              ║
║   Agents: Gemini · ChatGPT · Claude   │  Reviewer: Codex     ║
║   Debate rounds run, bugs checked, consensus delivered.      ║
╚══════════════════════════════════════════════════════════════╝{C.RESET}

{C.DIM}Commands:
  /sessions  — list past sessions       /history — show current session
  /new       — start new session         /clear   — clear current session
  /help      — show this help            /quit    — exit
{C.RESET}
"""


async def main() -> None:
    """Run the interactive CLI."""
    print(BANNER)

    orch = Orchestrator()
    await orch.initialize()

    session_id: str | None = None
    print(f"{C.GREEN}✓ System ready.{C.RESET} Type your question or a command.\n")

    try:
        while True:
            try:
                user_input = input(f"{C.BOLD}{C.BLUE}You ❯ {C.RESET}").strip()
            except EOFError:
                break

            if not user_input:
                continue

            # ── Commands ─────────────────────────────────────────────
            if user_input.startswith("/"):
                cmd = user_input.lower().split()[0]

                if cmd in ("/quit", "/exit", "/q"):
                    print(f"\n{C.CYAN}Goodbye! 👋{C.RESET}")
                    break

                elif cmd == "/sessions":
                    sessions = await orch.get_sessions()
                    if not sessions:
                        print(f"{C.DIM}No sessions yet.{C.RESET}\n")
                    else:
                        print(f"\n{C.BOLD}Sessions:{C.RESET}")
                        for s in sessions:
                            marker = " ← current" if s["id"] == session_id else ""
                            print(f"  {C.CYAN}{s['id'][:8]}...{C.RESET} {s['title']}{C.GREEN}{marker}{C.RESET}")
                        print()

                elif cmd == "/history":
                    if not session_id:
                        print(f"{C.YELLOW}No active session.{C.RESET}\n")
                    else:
                        history = await orch.get_history(session_id)
                        print(f"\n{C.BOLD}History ({len(history)} messages):{C.RESET}")
                        for msg in history:
                            role_color = C.BLUE if msg["role"] == "user" else C.GREEN
                            print(f"  {role_color}[{msg['role']}]{C.RESET} {msg['content'][:120]}")
                        print()

                elif cmd == "/new":
                    session_id = None
                    print(f"{C.GREEN}New session started.{C.RESET}\n")

                elif cmd == "/clear":
                    if session_id:
                        await orch.clear_session(session_id)
                        print(f"{C.RED}Session cleared.{C.RESET}")
                    session_id = None
                    print()

                elif cmd == "/help":
                    print(BANNER)

                else:
                    print(f"{C.RED}Unknown command: {cmd}{C.RESET}\n")

                continue

            # ── Run debate ───────────────────────────────────────────
            print(f"\n{C.YELLOW}⏳ Debating... (this takes a moment){C.RESET}\n")

            try:
                result = await orch.ask(user_input, session_id)
                session_id = result["session_id"]

                # Show answer
                print(f"\n{C.GREEN}{C.BOLD}{'═' * 60}")
                print(f"  ✅  CONSENSUS ANSWER")
                print(f"{'═' * 60}{C.RESET}\n")
                print(result["answer"])
                print(f"\n{C.GREEN}{'═' * 60}{C.RESET}\n")

                # Show debug info
                debug = result.get("debug", {})
                if debug.get("agents_used"):
                    agents_str = ", ".join(debug["agents_used"])
                    print(f"{C.DIM}Agents: {agents_str} │ Rounds: {debug.get('rounds_run', '?')}{C.RESET}")

                bug_report = debug.get("bug_report")
                if bug_report and bug_report.get("has_bugs"):
                    print(f"{C.RED}⚠ Codex found issues (severity: {bug_report['severity']}): {bug_report.get('summary', '')}{C.RESET}")
                elif bug_report is not None:
                    print(f"{C.GREEN}✓ Codex: No bugs found{C.RESET}")
                else:
                    print(f"{C.DIM}Codex: skipped (unavailable){C.RESET}")

                print()

            except Exception as e:
                logger.error(f"Error during debate: {e}", exc_info=True)
                print(f"\n{C.RED}Error: {e}{C.RESET}\n")

    finally:
        await orch.shutdown()


def cli_entry():
    """Package entry point."""
    asyncio.run(main())


if __name__ == "__main__":
    cli_entry()
