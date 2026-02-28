"""
FastAPI REST server for the multi-agent debate system.

Run:
    uvicorn app:app --host 127.0.0.1 --port 8000 --reload
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.settings import get_settings
from core.orchestrator import Orchestrator
from security.auth import verify_api_key, check_rate_limit

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")

# ── App state ────────────────────────────────────────────────────────

_orchestrator: Orchestrator | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start / stop the orchestrator with the server."""
    global _orchestrator
    _orchestrator = Orchestrator()
    await _orchestrator.initialize()
    logger.info("API server ready.")
    yield
    await _orchestrator.shutdown()
    logger.info("API server shut down.")


# ── FastAPI app ──────────────────────────────────────────────────────

app = FastAPI(
    title="Multi-Agent Debate API",
    description="Gemini · ChatGPT · Claude debate your questions; Codex checks for bugs.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request / Response models ────────────────────────────────────────

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=10_000)
    session_id: str | None = Field(default=None)


class AskResponse(BaseModel):
    answer: str
    session_id: str
    debug: dict[str, Any] = {}


class SessionResponse(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


# ── Routes ───────────────────────────────────────────────────────────

@app.post("/ask", response_model=AskResponse)
async def ask_question(
    req: AskRequest,
    api_key: str = Depends(verify_api_key),
):
    """Submit a question for multi-agent debate."""
    check_rate_limit(api_key)
    assert _orchestrator
    result = await _orchestrator.ask(req.question, req.session_id)
    return AskResponse(**result)


@app.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(api_key: str = Depends(verify_api_key)):
    """List all conversation sessions."""
    assert _orchestrator
    return await _orchestrator.get_sessions()


@app.get("/history/{session_id}")
async def get_history(
    session_id: str,
    api_key: str = Depends(verify_api_key),
):
    """Get conversation history for a session."""
    assert _orchestrator
    return await _orchestrator.get_history(session_id)


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    api_key: str = Depends(verify_api_key),
):
    """Delete a session and all its data."""
    assert _orchestrator
    await _orchestrator.clear_session(session_id)
    return {"status": "deleted", "session_id": session_id}


@app.get("/health")
async def health():
    """Health check."""
    settings = get_settings()
    return {
        "status": "ok",
        "agents": settings.get_available_agents(),
        "debate_rounds": settings.debate_rounds,
    }


# ── Root redirect + static files ────────────────────────────────────

@app.get("/")
async def root():
    """Redirect root to the web UI."""
    return RedirectResponse(url="/web/index.html")


# Mount static files LAST (so API routes take priority)
_web_dir = Path(__file__).resolve().parent / "web"
if _web_dir.is_dir():
    app.mount("/web", StaticFiles(directory=str(_web_dir)), name="web")
