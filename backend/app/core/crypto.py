"""Encryption at rest (AES-256-GCM) with the key held in the OS credential store.

If no secure key store is available the application still works, but it reports
encryption as OFF. It never claims protection it does not provide.
"""
from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .config import get_settings
from .errors import AppError

SERVICE = "MedPlain"
MAGIC = b"MPE1"


def _keyring() -> Any:
    """Return the keyring module only when a real, OS-backed store is present."""
    try:
        import keyring

        name = type(keyring.get_keyring()).__module__
        if any(bad in name for bad in ("fail", "null", "plaintext")):
            return None
        return keyring
    except Exception:
        return None


@dataclass(frozen=True)
class KeyState:
    key: bytes | None
    source: str  # keyring | env | none
    reason: str


def _store_id(folder: Path) -> str:
    """A random name for this data folder, kept inside it, so the key is still found after the folder is moved."""
    f = folder / "store-id"
    if not f.exists():
        folder.mkdir(parents=True, exist_ok=True)
        f.write_text(uuid4().hex, "ascii")
    return str(UUID(f.read_text("ascii").strip()))


@lru_cache
def key_state() -> KeyState:
    s = get_settings()
    if s.key_source == "off":
        return KeyState(None, "none", "Encryption is turned off in the configuration.")
    if s.key_source == "env" or s.encryption_key:
        try:
            key = base64.urlsafe_b64decode(s.encryption_key)
        except ValueError:
            key = b""
        if len(key) != 32:
            raise RuntimeError("MEDPLAIN_ENCRYPTION_KEY must be 32 bytes, url-safe base64 encoded")
        return KeyState(key, "env", "The key comes from an environment variable.")
    kr = _keyring()
    if kr is None:
        return KeyState(None, "none", "No secure operating-system key store was found.")
    try:
        name = f"document-key:{_store_id(s.data_dir)}"
        stored = kr.get_password(SERVICE, name)
        if not stored:
            stored = base64.urlsafe_b64encode(os.urandom(32)).decode()
            kr.set_password(SERVICE, name, stored)
            if kr.get_password(SERVICE, name) != stored:
                raise RuntimeError("key store did not keep the key")
        return KeyState(base64.urlsafe_b64decode(stored), "keyring", "The key is kept in your operating system's credential store.")
    except Exception:
        return KeyState(None, "none", "The operating-system key store could not be used.")


def encrypt(data: bytes) -> bytes:
    key = key_state().key
    if key is None:
        return data
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(key).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes) -> bytes:
    if not blob.startswith(MAGIC):
        return blob
    key = key_state().key
    if key is None:
        raise AppError("key_unavailable", "This item is encrypted and its key is not available on this computer.", 409)
    try:
        return AESGCM(key).decrypt(blob[4:16], blob[16:], MAGIC)
    except InvalidTag:
        raise AppError("decrypt_failed", "This item could not be unlocked with the current key.", 409) from None


def get_secret(name: str) -> str | None:
    kr = _keyring() if get_settings().key_source != "off" else None
    if kr is None:
        return None
    try:
        value: str | None = kr.get_password(SERVICE, name)
        return value
    except Exception:
        return None


def set_secret(name: str, value: str | None) -> None:
    kr = _keyring() if get_settings().key_source != "off" else None
    if kr is None:
        raise AppError(
            "no_key_store",
            "This computer has no secure key store that MedPlain can use. Put the key in the .env file on the server instead.",
            409,
        )
    if value:
        kr.set_password(SERVICE, name, value)
    elif kr.get_password(SERVICE, name) is not None:
        kr.delete_password(SERVICE, name)
