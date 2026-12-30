"""Secret storage. Secrets never enter the database, logs, API responses or backups.

Windows uses Credential Manager through `keyring`. Elsewhere, or when that is unavailable, secrets go to an
AES-GCM file whose key sits beside it with owner-only permissions: this protects a copied database or
backup, not a machine whose user account is already compromised.
"""

from __future__ import annotations

import base64
import json
import os
import secrets as rnd
import sys
import threading
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SERVICE = "RevenueOS"
# Credential Manager limits one blob to 2560 bytes (UTF-16), so long OAuth tokens are split.
CHUNK = 1000


class KeyringStore:
    name = "windows-credential-manager"

    def __init__(self):
        import keyring

        self.k = keyring

    def get(self, key: str) -> str | None:
        head = self.k.get_password(SERVICE, key)
        if head is None or not head.startswith("chunks:"):
            return head
        parts = [self.k.get_password(SERVICE, f"{key}#{i}") for i in range(int(head[7:]))]
        return None if None in parts else "".join(parts)

    def set(self, key: str, value: str) -> None:
        self.delete(key)
        parts = [value[i:i + CHUNK] for i in range(0, len(value), CHUNK)]
        for i, p in enumerate(parts):
            self.k.set_password(SERVICE, f"{key}#{i}", p)
        self.k.set_password(SERVICE, key, f"chunks:{len(parts)}")

    def delete(self, key: str) -> None:
        head = self.k.get_password(SERVICE, key)
        if head is None:
            return
        n = int(head[7:]) if head.startswith("chunks:") else 0
        for k in [key, *(f"{key}#{i}" for i in range(n))]:
            if self.k.get_password(SERVICE, k) is not None:
                self.k.delete_password(SERVICE, k)


class FileStore:
    name = "encrypted-file"

    def __init__(self, directory: Path):
        self.file = directory / "secrets.enc"
        self.keyfile = directory / "secrets.key"
        self.lock = threading.Lock()

    def _key(self) -> bytes:
        if not self.keyfile.exists():
            if self.file.exists():
                raise RuntimeError("secrets.key is missing; the stored secrets cannot be read")
            fd = os.open(self.keyfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(base64.b64encode(AESGCM.generate_key(256)))
        return base64.b64decode(self.keyfile.read_bytes())

    def _load(self) -> dict:
        if not self.file.exists():
            return {}
        raw = self.file.read_bytes()
        return json.loads(AESGCM(self._key()).decrypt(raw[:12], raw[12:], None))

    def _save(self, data: dict) -> None:
        nonce = rnd.token_bytes(12)
        blob = nonce + AESGCM(self._key()).encrypt(nonce, json.dumps(data).encode(), None)
        tmp = self.file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        os.replace(tmp, self.file)

    def get(self, key: str) -> str | None:
        with self.lock:
            return self._load().get(key)

    def set(self, key: str, value: str) -> None:
        with self.lock:
            d = self._load()
            d[key] = value
            self._save(d)

    def delete(self, key: str) -> None:
        with self.lock:
            d = self._load()
            if d.pop(key, None) is not None:
                self._save(d)


def open_store(directory: Path, backend: str = "auto"):
    if backend == "keyring" or (backend == "auto" and sys.platform == "win32"):
        return KeyringStore()
    return FileStore(directory)
