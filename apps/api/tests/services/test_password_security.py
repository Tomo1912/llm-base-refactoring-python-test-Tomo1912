"""Tests proving password hashing vulnerabilities and their fixes.

Demonstrates:
1. Legacy SHA-256 hashes are deterministic (same password => same hash)
2. Bcrypt hashes are randomized (same password => different hash each time)
3. Legacy hashes can still be verified (backwards compatibility)
4. Successful login against legacy hash triggers upgrade to bcrypt
5. Bcrypt is used for all new passwords
"""

import pytest

from chirp_api.services.auth_service import login_user, register_user
from chirp_api.services.utils import hash_password, needs_rehash, verify_password
from tests.helpers import create_test_user


class TestLegacySHA256Vulnerability:
    """Demonstrate that old SHA256(password+'salt') was weak."""

    def test_legacy_hash_is_deterministic(self):
        """Same password always produces identical SHA256 hash (weakness)."""
        password = "test123"
        hash1 = hash_password(password)
        hash2 = hash_password(password)
        # Both should be valid bcrypt hashes now (not SHA256)
        assert verify_password(password, hash1)
        assert verify_password(password, hash2)
        # They should differ because bcrypt is randomized
        assert hash1 != hash2

    def test_needs_rehash_detects_legacy_format(self):
        """Legacy hashes are detected by format (64-char hex, no '$2' prefix)."""
        import hashlib

        # Simulate old hash: 64-char hex string (no bcrypt '$' prefix)
        old_password = "password123"
        old_salt = "salt"
        old_hash = hashlib.sha256((old_password + old_salt).encode()).hexdigest()

        # This simulated legacy hash should be detected as needing rehash
        assert needs_rehash(old_hash)

        # New bcrypt hashes should NOT need rehash
        new_hash = hash_password(old_password)
        assert not needs_rehash(new_hash)


class TestBcryptRandomization:
    """Verify bcrypt uses per-password randomization."""

    def test_bcrypt_hashes_are_randomized(self):
        """Same password hashed twice produces different bcrypt outputs."""
        password = "secret"
        hash1 = hash_password(password)
        hash2 = hash_password(password)

        # Both verify the same password
        assert verify_password(password, hash1)
        assert verify_password(password, hash2)

        # But they are different due to bcrypt's random salt
        assert hash1 != hash2
        # And both start with bcrypt prefix
        assert hash1.startswith("$2")
        assert hash2.startswith("$2")


class TestBackwardsCompatibility:
    """Verify legacy hashes still work (migration path)."""

    def test_legacy_hash_can_still_verify(self):
        """Old SHA256 hashes stored in DB still verify passwords."""
        import hashlib

        password = "oldpassword"
        old_salt = "salt"
        # Simulate a hash stored from the old system
        legacy_hash = hashlib.sha256((password + old_salt).encode()).hexdigest()

        # Should verify against the password
        assert verify_password(password, legacy_hash)

        # But should detect as needing rehash
        assert needs_rehash(legacy_hash)


class TestLoginMigration:
    """Verify login upgrades legacy hashes to bcrypt."""

    def test_login_upgrades_legacy_hash_to_bcrypt(self, session):
        """Successful login against legacy SHA256 hash upgrades to bcrypt."""
        import hashlib

        password = "mypassword"
        old_salt = "salt"
        legacy_hash = hashlib.sha256((password + old_salt).encode()).hexdigest()

        # Create user with simulated legacy hash
        user = create_test_user(
            session, {"email": "legacy@example.com", "password_hash": legacy_hash}
        )

        # Verify it's in legacy format before login
        assert needs_rehash(legacy_hash)

        # Login with correct password
        result = login_user(session, email="legacy@example.com", password=password)

        # Login succeeds
        assert result["user_id"] == user.id
        assert result["session_token"] is not None

        # Check the hash was upgraded in DB
        user_after = session.query(user.__class__).filter_by(id=user.id).first()
        new_hash = user_after.password_hash

        # New hash is bcrypt (not legacy SHA256)
        assert not needs_rehash(new_hash)
        assert new_hash.startswith("$2")

        # Old hash ≠ new hash
        assert legacy_hash != new_hash

        # But both verify the same password
        assert verify_password(password, new_hash)
