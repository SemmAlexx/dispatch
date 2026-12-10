import base64
import fcntl
import hashlib
import hmac
import os
import re
import secrets
import time
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(24))


def password_hash(value):
    return PASSWORDS.hash(value)


def password_matches(hashed, value):
    try:
        return PASSWORDS.verify(hashed or DUMMY_HASH, value)
    except (VerificationError, InvalidHashError):
        return False


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def signature(secret, timestamp, body):
    return hmac.new(
        secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()


def verify_signature(secret, timestamp, body, supplied, clock=None):
    if not re.fullmatch(r"[0-9]{1,12}", timestamp or "") or not re.fullmatch(
        r"[a-f0-9]{64}", supplied or ""
    ):
        return False
    try:
        age = abs((time.time() if clock is None else clock) - int(timestamp))
        if age > 300 or len(supplied) != 64:
            return False
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(
        signature(secret, timestamp, body).encode(), supplied.encode()
    )


class Vault:
    def __init__(self, directory, require_existing=False):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / "master.key"
        guard = os.open(directory / ".master-key.lock", os.O_RDWR | os.O_CREAT, 0o600)
        with os.fdopen(guard, "a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if require_existing and not path.is_file():
                raise RuntimeError(
                    "The matching runtime master key is missing. Restore it; no replacement was generated."
                )
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(AESGCM.generate_key(bit_length=256))
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                pass
            key = path.read_bytes()
            if len(key) != 32:
                raise RuntimeError(
                    "The runtime master key is invalid. Restore the matching key before starting."
                )
            self.aes = AESGCM(key)

    def seal(self, value, purpose):
        nonce = os.urandom(12)
        return base64.urlsafe_b64encode(
            nonce + self.aes.encrypt(nonce, value.encode(), purpose.encode())
        ).decode()

    def open(self, value, purpose):
        data = base64.urlsafe_b64decode(value)
        return self.aes.decrypt(data[:12], data[12:], purpose.encode()).decode()
