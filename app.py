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

from fastapi import Depends, FastAPI, HTTPException, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config.settings import get_settings
from core.orchestrator import Orchestrator
from security.auth import verify_api_key, check_rate_limit
from security.user_auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_reset_token,
    decode_token,
    get_current_user,
)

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

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., min_length=5, max_length=100)
    password: str = Field(..., min_length=6, max_length=100)
    security_question: str = Field(default="", max_length=200)
    security_answer: str = Field(default="", max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5)
    password: str = Field(..., min_length=1)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5)
    security_answer: str = Field(..., min_length=1)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=100)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=10_000)
    session_id: str | None = Field(default=None)
    project_id: str | None = Field(default=None)


class AskResponse(BaseModel):
    answer: str
    session_id: str
    debug: dict[str, Any] = {}


class SessionResponse(BaseModel):
    id: str
    title: str
    project_id: str = ""
    created_at: str
    updated_at: str


class CreateProjectRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    instructions: str = Field(default="", max_length=5_000)
    color: str = Field(default="#7c6deb", max_length=20)


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    instructions: str | None = Field(default=None, max_length=5_000)
    color: str | None = Field(default=None, max_length=20)
    pinned: bool | None = None


class AssignProjectRequest(BaseModel):
    project_id: str | None = None


# ═════════════════════════════════════════════════════════════════════
# AUTH ROUTES
# ═════════════════════════════════════════════════════════════════════

@app.post("/auth/register")
async def register(req: RegisterRequest):
    """Register a new user account."""
    assert _orchestrator
    store = _orchestrator._store

    # Check if email already exists
    existing = await store.get_user_by_email(req.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    # Check if username already exists
    existing = await store.get_user_by_username(req.username)
    if existing:
        raise HTTPException(status_code=400, detail="Username already taken")

    # Hash password & security answer
    pw_hash = hash_password(req.password)
    sa_hash = hash_password(req.security_answer.lower().strip()) if req.security_answer else ""

    user_id = await store.create_user(
        username=req.username,
        email=req.email,
        password_hash=pw_hash,
        security_question=req.security_question,
        security_answer_hash=sa_hash,
    )

    # Auto-login: return token
    token = create_access_token(user_id, req.username)

    return {
        "message": "Account created successfully",
        "access_token": token,
        "user": {"id": user_id, "username": req.username, "email": req.email},
    }


@app.post("/auth/login")
async def login(req: LoginRequest):
    """Login with email and password."""
    assert _orchestrator
    store = _orchestrator._store

    user = await store.get_user_by_email(req.email)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user["id"], user["username"])

    return {
        "access_token": token,
        "user": {"id": user["id"], "username": user["username"], "email": user["email"]},
    }


@app.post("/auth/forgot-password")
async def forgot_password(req: ForgotPasswordRequest):
    """Verify security answer and return a reset token."""
    assert _orchestrator
    store = _orchestrator._store

    user = await store.get_user_by_email(req.email)
    if not user:
        raise HTTPException(status_code=404, detail="No account with that email")

    if not user["security_answer_hash"]:
        raise HTTPException(
            status_code=400,
            detail="No security question set for this account",
        )

    if not verify_password(req.security_answer.lower().strip(), user["security_answer_hash"]):
        raise HTTPException(status_code=401, detail="Incorrect security answer")

    reset_token = create_reset_token(user["id"])
    return {
        "message": "Security answer verified. Use the reset token to set a new password.",
        "reset_token": reset_token,
    }


@app.post("/auth/reset-password")
async def reset_password(req: ResetPasswordRequest):
    """Reset password using a reset token."""
    assert _orchestrator
    store = _orchestrator._store

    payload = decode_token(req.token)
    if payload.get("type") != "reset":
        raise HTTPException(status_code=400, detail="Invalid reset token")

    user_id = payload["sub"]
    new_hash = hash_password(req.new_password)
    await store.update_password(user_id, new_hash)

    return {"message": "Password reset successfully. Please login with your new password."}


@app.get("/auth/me")
async def get_me(user: dict = Depends(get_current_user)):
    """Get the currently logged-in user's info."""
    assert _orchestrator
    store = _orchestrator._store
    user_data = await store.get_user_by_id(user["user_id"])
    if not user_data:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "id": user_data["id"],
        "username": user_data["username"],
        "email": user_data["email"],
    }


# ═════════════════════════════════════════════════════════════════════
# CHAT ROUTES (user-scoped)
# ═════════════════════════════════════════════════════════════════════

@app.post("/ask", response_model=AskResponse)
async def ask_question(
    question: str = Form(...),
    session_id: str | None = Form(None),
    project_id: str | None = Form(None),
    file: UploadFile | None = File(None),
    user: dict = Depends(get_current_user),
):
    """Submit a question for multi-agent debate (supports file attachment)."""
    assert _orchestrator
    store = _orchestrator._store

    # Verify session ownership if continuing a session
    if session_id:
        owner = await _orchestrator.get_session_owner(session_id)
        if owner and owner != user["user_id"]:
            raise HTTPException(status_code=403, detail="Not your session")

    # If project has custom instructions, prepend them
    full_question = question
    if project_id:
        instructions = await store.get_project_instructions(project_id)
        if instructions:
            full_question = f"[Project Instructions: {instructions}]\n\n{question}"

    # Handle file data
    file_data = None
    file_name = None
    if file:
        file_data = await file.read()
        file_name = file.filename

    result = await _orchestrator.ask(
        full_question,
        session_id,
        user_id=user["user_id"],
        project_id=project_id,
        file_data=file_data,
        file_name=file_name
    )
    return AskResponse(**result)


@app.get("/sessions", response_model=list[SessionResponse])
async def list_sessions(
    sort: str = "recent",
    user: dict = Depends(get_current_user),
):
    """List the current user's conversation sessions. sort=recent|oldest|alpha"""
    assert _orchestrator
    sessions = await _orchestrator.get_sessions(user_id=user["user_id"])

    if sort == "oldest":
        sessions.sort(key=lambda s: s.get("created_at", ""))
    elif sort == "alpha":
        sessions.sort(key=lambda s: s.get("title", "").lower())
    # default "recent" — already sorted by updated_at DESC

    return sessions


@app.get("/history/{session_id}")
async def get_history(
    session_id: str,
    user: dict = Depends(get_current_user),
):
    """Get conversation history for a session (must be owned by user)."""
    assert _orchestrator
    owner = await _orchestrator.get_session_owner(session_id)
    if owner and owner != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your session")
    return await _orchestrator.get_history(session_id)


@app.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    user: dict = Depends(get_current_user),
):
    """Delete a session (must be owned by user)."""
    assert _orchestrator
    owner = await _orchestrator.get_session_owner(session_id)
    if owner and owner != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your session")
    await _orchestrator.clear_session(session_id)
    return {"status": "deleted", "session_id": session_id}


@app.put("/sessions/{session_id}/project")
async def assign_session_project(
    session_id: str,
    req: AssignProjectRequest,
    user: dict = Depends(get_current_user),
):
    """Move a session into (or out of) a project."""
    assert _orchestrator
    store = _orchestrator._store
    owner = await store.get_session_owner(session_id)
    if owner and owner != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your session")
    await store.assign_session_to_project(session_id, req.project_id)
    return {"status": "updated", "session_id": session_id, "project_id": req.project_id}


# ═════════════════════════════════════════════════════════════════════
# PROJECT ROUTES
# ═════════════════════════════════════════════════════════════════════

@app.post("/projects")
async def create_project(req: CreateProjectRequest, user: dict = Depends(get_current_user)):
    """Create a new project."""
    assert _orchestrator
    store = _orchestrator._store
    project = await store.create_project(
        user_id=user["user_id"],
        name=req.name,
        description=req.description,
        instructions=req.instructions,
        color=req.color,
    )
    return project


@app.get("/projects")
async def list_projects(user: dict = Depends(get_current_user)):
    """List the current user's projects."""
    assert _orchestrator
    store = _orchestrator._store
    return await store.list_projects(user["user_id"])


@app.get("/projects/{project_id}")
async def get_project(project_id: str, user: dict = Depends(get_current_user)):
    """Get a project and its sessions."""
    assert _orchestrator
    store = _orchestrator._store
    project = await store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project["user_id"] != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your project")
    sessions = await store.list_sessions(user_id=user["user_id"], project_id=project_id)
    project["sessions"] = sessions
    return project


@app.put("/projects/{project_id}")
async def update_project(project_id: str, req: UpdateProjectRequest, user: dict = Depends(get_current_user)):
    """Update a project's fields."""
    assert _orchestrator
    store = _orchestrator._store
    project = await store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project["user_id"] != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your project")
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    if updates:
        await store.update_project(project_id, **updates)
    return {"status": "updated", "project_id": project_id}


@app.delete("/projects/{project_id}")
async def delete_project(project_id: str, user: dict = Depends(get_current_user)):
    """Delete a project (its sessions become unassigned)."""
    assert _orchestrator
    store = _orchestrator._store
    project = await store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project["user_id"] != user["user_id"]:
        raise HTTPException(status_code=403, detail="Not your project")
    await store.delete_project(project_id)
    return {"status": "deleted", "project_id": project_id}


@app.get("/projects/{project_id}/sessions", response_model=list[SessionResponse])
async def list_project_sessions(project_id: str, user: dict = Depends(get_current_user)):
    """List sessions within a specific project."""
    assert _orchestrator
    store = _orchestrator._store
    return await store.list_sessions(user_id=user["user_id"], project_id=project_id)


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
    """Redirect root to the auth page."""
    return RedirectResponse(url="/web/auth.html")


# Mount static files LAST (so API routes take priority)
_web_dir = Path(__file__).resolve().parent / "web"
if _web_dir.is_dir():
    app.mount("/web", StaticFiles(directory=str(_web_dir)), name="web")
