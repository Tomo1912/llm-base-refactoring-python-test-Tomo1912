"""Tests proving that role authority comes from the database, not JWT claims.

Demonstrates the trust establishment fix: even if a token is created with
role="admin", the server ignores that claim and reads the real role from DB.
"""

import pytest
import jwt

from chirp_api.middleware.auth import create_session_token, require_admin, require_super_admin
from tests.helpers import create_test_user


class TestRoleAuthorityFromDatabase:
    """Verify that role checks re-read from DB, not from JWT claim."""

    def test_admin_claim_ignored_user_role_in_db(self, session):
        """Token with role='admin' but DB role='user' fails admin checks."""
        # Create a regular user
        user = create_test_user(session, {"email": "user@example.com", "role": "user"})

        # Create a token claiming the user is admin (vulnerability scenario)
        token = create_session_token(user.id, user.username, role="admin")

        # Decode to verify the token does contain role="admin" in its claims
        decoded = jwt.decode(token, options={"verify_signature": False})
        assert decoded["role"] == "admin", "Token should have admin claim"

        # But when we call require_admin, it should check the DB and reject
        auth_context = {"user_id": user.id, "username": user.username, "role": "admin"}

        # This should raise Exception because the DB says role="user"
        with pytest.raises(Exception, match="Admin access required"):
            require_admin(auth_context)

    def test_super_admin_claim_ignored_user_role_in_db(self, session):
        """Token with role='admin' but DB role='moderator' fails super admin checks."""
        user = create_test_user(session, {"email": "mod@example.com", "role": "moderator"})

        # Create token claiming super-admin
        token = create_session_token(user.id, user.username, role="admin")

        decoded = jwt.decode(token, options={"verify_signature": False})
        assert decoded["role"] == "admin"

        auth_context = {"user_id": user.id, "username": user.username, "role": "admin"}

        # Should reject because DB says moderator, not admin
        with pytest.raises(Exception, match="Super admin access required"):
            require_super_admin(auth_context)

    def test_admin_check_succeeds_with_correct_db_role(self, session):
        """Token with role='user' but DB role='admin' succeeds admin check."""
        user = create_test_user(session, {"email": "admin@example.com", "role": "admin"})

        # Token claims only user role
        token = create_session_token(user.id, user.username, role="user")

        decoded = jwt.decode(token, options={"verify_signature": False})
        assert decoded["role"] == "user", "Token claims only user role"

        auth_context = {"user_id": user.id, "username": user.username, "role": "user"}

        # Should succeed because DB role is admin
        require_admin(auth_context)
        require_super_admin(auth_context)

    def test_moderator_passes_admin_check(self, session):
        """Moderator role should pass require_admin."""
        user = create_test_user(session, {"email": "moderator@example.com", "role": "moderator"})
        auth_context = {"user_id": user.id}

        # Should not raise
        require_admin(auth_context)

    def test_moderator_fails_super_admin_check(self, session):
        """Moderator role should fail require_super_admin."""
        user = create_test_user(session, {"email": "moderator@example.com", "role": "moderator"})
        auth_context = {"user_id": user.id}

        # Should raise
        with pytest.raises(Exception, match="Super admin access required"):
            require_super_admin(auth_context)
