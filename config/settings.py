"""
Centralized configuration — loads all settings from .env with validation.
"""

from __future__ import annotations

import os
from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings
from pydantic import Field, field_validator


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    # ── API Keys ──────────────────────────────────────────────────────
    google_api_key: str = Field(default="", description="Google Gemini API key")
    openai_api_key: str = Field(default="", description="OpenAI API key (ChatGPT + Codex)")
    anthropic_api_key: str = Field(default="", description="Anthropic Claude API key")
    apifreellm_api_key: str = Field(default="", description="APIFreeLLM API key")
    groq_api_key: str = Field(default="", description="Groq API key")

    # ── Model names ───────────────────────────────────────────────────
    gemini_model: str = Field(default="gemini-2.0-flash")
    chatgpt_model: str = Field(default="gpt-4o")
    claude_model: str = Field(default="claude-sonnet-4-20250514")
    codex_model: str = Field(default="gpt-4o")
    apifreellm_model: str = Field(default="apifreellm")
    groq_model: str = Field(default="llama-3.3-70b-versatile")

    # ── Debate settings ──────────────────────────────────────────────
    debate_rounds: int = Field(default=2, ge=1, le=5)
    max_codex_retries: int = Field(default=2, ge=0, le=5)

    # ── Security ─────────────────────────────────────────────────────
    encryption_key: str = Field(default="", description="Fernet encryption key for data at rest")
    api_secret_key: str = Field(default="", description="Secret key for API authentication")
    jwt_secret_key: str = Field(default="super-secret-jwt-key-change-me", description="Secret key for JWT token signing")

    # ── Server ───────────────────────────────────────────────────────
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000)

    # ── Database ─────────────────────────────────────────────────────
    database_path: str = Field(default="data/conversations.db")
    database_url: str = Field(default="", description="PostgreSQL connection URL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
    }

    # ── Validators ───────────────────────────────────────────────────
    @field_validator("database_path")
    @classmethod
    def ensure_db_directory(cls, v: str) -> str:
        """Create the database directory if it doesn't exist."""
        db_dir = Path(v).parent
        db_dir.mkdir(parents=True, exist_ok=True)
        return v

    def has_all_api_keys(self) -> bool:
        """Check whether all required API keys are configured."""
        return bool(
            self.google_api_key
            and self.openai_api_key
            and self.anthropic_api_key
            and not any(
                k.startswith("YOUR_")
                for k in [self.google_api_key, self.openai_api_key, self.anthropic_api_key]
            )
        )

    def get_available_agents(self) -> list[str]:
        """Return names of agents whose API keys are configured."""
        available = []
        if self.google_api_key and not self.google_api_key.startswith("YOUR_"):
            available.append("gemini")
        if self.openai_api_key and not self.openai_api_key.startswith("YOUR_"):
            available.extend(["chatgpt", "codex"])
        if self.anthropic_api_key and not self.anthropic_api_key.startswith("YOUR_"):
            available.append("claude")
        if self.apifreellm_api_key and not self.apifreellm_api_key.startswith("YOUR_"):
            available.append("apifreellm")
        if self.groq_api_key and not self.groq_api_key.startswith("YOUR_"):
            available.append("groq")
        return available


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached settings singleton."""
    return Settings()
