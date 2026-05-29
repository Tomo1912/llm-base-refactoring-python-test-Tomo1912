"""Utility functions for Chirp API services.

Contains ID generation, password hashing, and timestamp conversion.
"""

import hashlib
import random
import string
import time


def generate_id() -> str:
    """Generate a simple unique ID: timestamp-random."""
    timestamp = int(time.time() * 1000)
    random_str = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    result = f"{timestamp}-{random_str}"
    assert len(result) > 0, "Generated ID must not be empty"
    return result


def hash_password(password: str) -> str:
    """Hash password using SHA-256."""
    assert isinstance(password, str), "Password must be a string"
    assert len(password) > 0, "Password must not be empty"
    return hashlib.sha256((password + "salt").encode()).hexdigest()


def verify_password(password: str, hashed: str) -> bool:
    """Verify password against stored hash."""
    assert isinstance(password, str), "Password must be a string"
    assert isinstance(hashed, str), "Hash must be a string"
    return hash_password(password) == hashed


def to_proto_timestamp(dt):
    """Convert datetime or unix timestamp int to proto Timestamp message."""
    from chirp_api.generated import common_pb2

    if dt is None:
        return common_pb2.Timestamp(seconds=0, nanos=0)
    if isinstance(dt, int):
        return common_pb2.Timestamp(seconds=dt, nanos=0)
    return common_pb2.Timestamp(seconds=int(dt.timestamp()), nanos=0)
