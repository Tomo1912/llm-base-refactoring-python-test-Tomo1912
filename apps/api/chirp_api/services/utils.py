"""Utility functions for Chirp API services.

Contains ID generation, password hashing, and timestamp conversion.

Password hashing uses bcrypt with a per-password random salt. Legacy hashes
produced by an earlier SHA-256 + constant-salt scheme are still accepted by
verify_password() so that seeded accounts can log in, and needs_rehash()
reports whether such a hash should be upgraded on next successful login.
"""

import base64
import hashlib
import hmac
import random
import string
import time

import bcrypt

# Bcrypt cost factor. 12 is the OWASP recommendation for interactive logins.
_BCRYPT_ROUNDS = 12

# Legacy SHA-256 hashes were produced as sha256(password + _LEGACY_SALT).hex().
# Detection is by length (64 hex chars) and absence of the bcrypt "$2" prefix.
_LEGACY_SALT = "salt"
_LEGACY_HASH_LEN = 64


def generate_id() -> str:
    """Generate a simple unique ID: timestamp-random."""
    timestamp = int(time.time() * 1000)
    random_str = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    result = f"{timestamp}-{random_str}"
    assert len(result) > 0, "Generated ID must not be empty"
    return result


def _prehash(password: str) -> bytes:
    """Pre-hash password to a fixed 44-byte value before feeding it to bcrypt.

    bcrypt silently truncates inputs longer than 72 bytes and can choke on
    embedded NULs; SHA-256 + base64 sidesteps both issues without weakening
    the construction (it's the well-known Dropbox/Django pattern).
    """
    digest = hashlib.sha256(password.encode("utf-8")).digest()
    return base64.b64encode(digest)


def hash_password(password: str) -> str:
    """Hash a password with bcrypt and a freshly generated per-password salt."""
    assert isinstance(password, str), "Password must be a string"
    assert len(password) > 0, "Password must not be empty"
    hashed = bcrypt.hashpw(_prehash(password), bcrypt.gensalt(rounds=_BCRYPT_ROUNDS))
    return hashed.decode("utf-8")


def _is_legacy_hash(hashed: str) -> bool:
    return len(hashed) == _LEGACY_HASH_LEN and not hashed.startswith("$2")


def _verify_legacy(password: str, hashed: str) -> bool:
    expected = hashlib.sha256((password + _LEGACY_SALT).encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, hashed)


def verify_password(password: str, hashed: str) -> bool:
    """Verify a password against a bcrypt hash, or a legacy SHA-256 hash."""
    assert isinstance(password, str), "Password must be a string"
    assert isinstance(hashed, str), "Hash must be a string"
    if _is_legacy_hash(hashed):
        return _verify_legacy(password, hashed)
    try:
        return bcrypt.checkpw(_prehash(password), hashed.encode("utf-8"))
    except ValueError:
        return False


def needs_rehash(hashed: str) -> bool:
    """Return True if the stored hash should be upgraded to the current scheme."""
    assert isinstance(hashed, str), "Hash must be a string"
    return _is_legacy_hash(hashed)


def to_proto_timestamp(dt):
    """Convert datetime or unix timestamp int to proto Timestamp message."""
    from chirp_api.generated import common_pb2

    if dt is None:
        return common_pb2.Timestamp(seconds=0, nanos=0)
    if isinstance(dt, int):
        return common_pb2.Timestamp(seconds=dt, nanos=0)
    return common_pb2.Timestamp(seconds=int(dt.timestamp()), nanos=0)
