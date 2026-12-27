"""Encrypted secret vault for SHADOW-CORE-AI.

Uses `cryptography.fernet` when installed. Otherwise falls back to a pure-stdlib
authenticated stream cipher (PBKDF2-HMAC-SHA256 + SHA-256 CTR + HMAC-SHA256
Encrypt-then-MAC) and honestly reports the active backend name.
"""

import base64
import hashlib
import hmac
import os
import secrets as pysecrets
import stat
import struct

from . import config

try:
    from cryptography.fernet import Fernet  # type: ignore
    _HAS_FERNET = True
except ImportError:
    Fernet = None
    _HAS_FERNET = False


def backend_name() -> str:
    return "fernet-aes128-cbc-hmac" if _HAS_FERNET else "stdlib-pbkdf2-ctr-hmac-sha256"


def _load_or_create_master_key() -> bytes:
    env_key = os.getenv("SHADOW_MASTER_KEY", "").strip()
    if env_key:
        return hashlib.sha256(env_key.encode("utf-8")).digest()
    config.ensure_dirs()
    key_path = config.KEY_PATH
    if key_path.exists():
        raw = key_path.read_bytes().strip()
        if len(raw) >= 32:
            return base64.urlsafe_b64decode(raw)[:32] if _looks_b64(raw) else raw[:32]
    key = pysecrets.token_bytes(32)
    encoded = base64.urlsafe_b64encode(key)
    fd = os.open(str(key_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, encoded)
    finally:
        os.close(fd)
    try:
        os.chmod(key_path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return key


def _looks_b64(data: bytes) -> bool:
    try:
        decoded = base64.urlsafe_b64decode(data)
        return len(decoded) == 32
    except Exception:
        return False


def _derive_subkeys(master_key: bytes, salt: bytes):
    derived = hashlib.pbkdf2_hmac("sha256", master_key, salt, 100_000, dklen=64)
    return derived[:32], derived[32:]


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hmac.new(enc_key, nonce + struct.pack(">Q", counter), hashlib.sha256).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def encrypt_secret(plaintext: str) -> tuple[str, str]:
    """Return (ciphertext_token, backend)."""
    if not isinstance(plaintext, str):
        raise ValueError("Secret value must be a string.")
    master = _load_or_create_master_key()
    raw = plaintext.encode("utf-8")
    if _HAS_FERNET:
        fernet_key = base64.urlsafe_b64encode(master)
        token = Fernet(fernet_key).encrypt(raw).decode("ascii")
        return token, "fernet-aes128-cbc-hmac"

    salt = pysecrets.token_bytes(16)
    nonce = pysecrets.token_bytes(16)
    enc_key, mac_key = _derive_subkeys(master, salt)
    stream = _keystream(enc_key, nonce, len(raw))
    ct = bytes(a ^ b for a, b in zip(raw, stream))
    body = b"SCV1" + salt + nonce + ct
    tag = hmac.new(mac_key, body, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(body + tag).decode("ascii"), "stdlib-pbkdf2-ctr-hmac-sha256"


def decrypt_secret(token: str, backend: str = "") -> str:
    master = _load_or_create_master_key()
    if backend == "fernet-aes128-cbc-hmac":
        if not _HAS_FERNET:
            raise RuntimeError("Secret was encrypted with cryptography.fernet; install 'cryptography' to read it.")
        fernet_key = base64.urlsafe_b64encode(master)
        return Fernet(fernet_key).decrypt(token.encode("ascii")).decode("utf-8")

    blob = base64.urlsafe_b64decode(token.encode("ascii"))
    if len(blob) < 4 + 16 + 16 + 32 or not blob.startswith(b"SCV1"):
        raise ValueError("Invalid encrypted secret format.")
    body, tag = blob[:-32], blob[-32:]
    salt = body[4:20]
    nonce = body[20:36]
    ct = body[36:]
    enc_key, mac_key = _derive_subkeys(master, salt)
    expected = hmac.new(mac_key, body, hashlib.sha256).digest()
    if not hmac.compare_digest(expected, tag):
        raise ValueError("Secret integrity verification failed (wrong master key or tampered data).")
    stream = _keystream(enc_key, nonce, len(ct))
    pt = bytes(a ^ b for a, b in zip(ct, stream))
    return pt.decode("utf-8")


def mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:2]}{'*' * min(10, len(value) - 4)}{value[-2:]}"
