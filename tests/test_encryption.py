"""
Tests for the encryption module.
"""

import pytest
from security.encryption import EncryptionManager


class TestEncryption:
    """Test AES encryption round-trips."""

    def setup_method(self):
        self.enc = EncryptionManager(passphrase="test-secret-key-123")

    def test_encrypt_decrypt_roundtrip(self):
        original = "Hello, this is a secret message!"
        encrypted = self.enc.encrypt(original)
        assert encrypted != original
        decrypted = self.enc.decrypt(encrypted)
        assert decrypted == original

    def test_empty_string(self):
        assert self.enc.encrypt("") == ""
        assert self.enc.decrypt("") == ""

    def test_unicode(self):
        original = "こんにちは世界 🌍 émojis and spëcial chars"
        encrypted = self.enc.encrypt(original)
        assert self.enc.decrypt(encrypted) == original

    def test_long_text(self):
        original = "x" * 100_000
        encrypted = self.enc.encrypt(original)
        assert self.enc.decrypt(encrypted) == original

    def test_wrong_key_fails(self):
        enc2 = EncryptionManager(passphrase="different-key-456")
        encrypted = self.enc.encrypt("secret")
        with pytest.raises(ValueError, match="Decryption failed"):
            enc2.decrypt(encrypted)

    def test_different_encryptions_differ(self):
        """Two encryptions of the same text should produce different ciphertexts (IV)."""
        text = "same input"
        e1 = self.enc.encrypt(text)
        e2 = self.enc.encrypt(text)
        assert e1 != e2  # Fernet includes a random IV
        assert self.enc.decrypt(e1) == self.enc.decrypt(e2)

    def test_auto_generate_key(self):
        import os
        old_val = os.environ.pop("ENCRYPTION_KEY", None)
        try:
            enc = EncryptionManager(passphrase="")
            assert enc.auto_generated is True
            # Should still work
            ct = enc.encrypt("test")
            assert enc.decrypt(ct) == "test"
        finally:
            if old_val is not None:
                os.environ["ENCRYPTION_KEY"] = old_val
