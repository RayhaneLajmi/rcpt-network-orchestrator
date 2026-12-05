import os
import stat
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken

from rcpt.paths import rcpt_home


class CredentialVault:
    """Encrypts and decrypts device credentials at rest using Fernet (AES-128-CBC + HMAC-SHA256)."""

    _KEY_ENV = "RCPT_VAULT_KEY"

    def __init__(self, key_path: Path | None = None):
        # Same folder as the session secret (RCPT_HOME), so one backup of that folder covers both.
        self.key_path = key_path or (rcpt_home() / "vault.key")
        self._fernet = Fernet(self._load_or_create_key())

    def _restrict_permissions(self) -> None:
        try:
            os.chmod(self.key_path, stat.S_IRUSR | stat.S_IWUSR)
        except Exception:
            pass

    def _load_or_create_key(self) -> bytes:
        env_key = os.environ.get(self._KEY_ENV)
        if env_key:
            return env_key.encode("utf-8")

        if self.key_path.exists():
            self._restrict_permissions()
            return self.key_path.read_bytes().strip()

        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        new_key = Fernet.generate_key()
        self.key_path.write_bytes(new_key)
        self._restrict_permissions()
        return new_key

    def encrypt(self, plaintext: str) -> str:
        if not plaintext:
            return ""
        if plaintext.startswith("enc::"):
            return plaintext
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")
        return f"enc::{token}"

    def decrypt(self, ciphertext: str) -> str:
        if not ciphertext:
            return ""
        if not ciphertext.startswith("enc::"):
            return ciphertext
        raw_token = ciphertext[5:].encode("utf-8")
        try:
            return self._fernet.decrypt(raw_token).decode("utf-8")
        except InvalidToken:
            return ""