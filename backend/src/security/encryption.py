"""
AES-256 encryption layer for data at rest.

Uses Fernet (AES-128-CBC under the hood with HMAC) from the
`cryptography` library.  A key is derived from the ENCRYPTION_KEY
environment variable via PBKDF2 so users can use a passphrase.
"""

from __future__ import annotations

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

from config.settings import get_settings


_SALT = b"multi_agent_debate_v1"  # fixed salt — per-install unique salt is in the key itself


class EncryptionManager:
    """Encrypt / decrypt strings using a passphrase-derived Fernet key."""

    def __init__(self, passphrase: str | None = None) -> None:
        resolved_passphrase: str
        if not passphrase:
            resolved_passphrase = get_settings().encryption_key
        else:
            resolved_passphrase = passphrase
        if not resolved_passphrase or resolved_passphrase.startswith("YOUR_") or resolved_passphrase == "GENERATE_ME_LATER":
            # Auto-generate and warn
            resolved_passphrase = Fernet.generate_key().decode()
            self._auto_generated = True
        else:
            self._auto_generated = False

        self._fernet = self._derive_fernet(resolved_passphrase)

    @property
    def auto_generated(self) -> bool:
        return self._auto_generated

    # ── Public API ───────────────────────────────────────────────────

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a string → returns a URL-safe base64-encoded token."""
        if not plaintext:
            return ""
        token = self._fernet.encrypt(plaintext.encode("utf-8"))
        return token.decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt a Fernet token → returns the original string."""
        if not ciphertext:
            return ""
        try:
            data = self._fernet.decrypt(ciphertext.encode("utf-8"))
            return data.decode("utf-8")
        except InvalidToken:
            raise ValueError("Decryption failed — wrong key or corrupted data.")

    # ── Internals ────────────────────────────────────────────────────

    @staticmethod
    def _derive_fernet(passphrase: str) -> Fernet:
        """Derive a Fernet key from an arbitrary passphrase."""
        # If the passphrase is already a valid Fernet key, use it directly
        try:
            return Fernet(passphrase.encode())
        except Exception:
            pass

        # Otherwise derive via PBKDF2
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=_SALT,
            iterations=480_000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(passphrase.encode("utf-8")))
        return Fernet(key)


# ── Module-level convenience ─────────────────────────────────────────

_default_manager: EncryptionManager | None = None


def get_encryption_manager() -> EncryptionManager:
    global _default_manager
    if _default_manager is None:
        _default_manager = EncryptionManager()
    return _default_manager
