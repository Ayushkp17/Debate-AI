"""
Input / output sanitisation to prevent prompt injection and data leaks.
"""

from __future__ import annotations

import re

# Patterns that might indicate prompt injection attempts
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(prior|previous|above)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:a|an)\s+", re.IGNORECASE),
    re.compile(r"system\s*:\s*", re.IGNORECASE),
    re.compile(r"<\|im_start\|>", re.IGNORECASE),
    re.compile(r"\[INST\]", re.IGNORECASE),
]

# Patterns that might leak sensitive information in responses
_LEAK_PATTERNS: list[re.Pattern] = [
    # API key patterns
    re.compile(r"sk-[a-zA-Z0-9]{20,}"),                           # OpenAI
    re.compile(r"sk-ant-[a-zA-Z0-9\-]{20,}"),                     # Anthropic
    re.compile(r"AIza[a-zA-Z0-9_\-]{30,}"),                       # Google
    # Generic secret patterns
    re.compile(r"(?:api[_-]?key|secret|password|token)\s*[:=]\s*\S+", re.IGNORECASE),
]


def sanitize_input(text: str) -> tuple[str, list[str]]:
    """
    Clean user input.

    Returns:
        (cleaned_text, list_of_warnings)
    """
    warnings: list[str] = []

    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            warnings.append(f"Potential prompt injection detected and neutralised: {pattern.pattern}")
            text = pattern.sub("[BLOCKED]", text)

    # Strip null bytes and other control characters (except newlines/tabs)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    return text.strip(), warnings


def sanitize_output(text: str) -> str:
    """Remove any accidentally leaked secrets from model output."""
    for pattern in _LEAK_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def is_safe_input(text: str) -> bool:
    """Quick check — returns False if any injection patterns are found."""
    return not any(p.search(text) for p in _INJECTION_PATTERNS)
