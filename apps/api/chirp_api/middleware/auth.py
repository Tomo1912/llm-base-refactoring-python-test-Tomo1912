"""JWT authentication middleware for Chirp API.

Uses PyJWT with HS256 signing.

Authorization (role checks) deliberately re-reads the user's role from the
database on every call rather than trusting the JWT's `role` claim, because
the token may have been minted by a caller we don't fully trust. Identity
(user_id) is taken from the JWT signature, but role is the database's truth.
"""

import os
import time

import jwt
from sqlalchemy import select

JWT_SECRET = os.environ.get("GRPC_JWT_SECRET", "chirp-grpc-jwt-secret-key-at-least-32-chars")

TOKEN_EXPIRY_SECONDS = 7 * 24 * 60 * 60  # 7 days


def _is_user_banned(user_id: str) -> bool:
    """Check if a user is banned by reading from the database.

    Imported lazily to avoid circular import between middleware and db.
    Returns True if banned, False if not banned or user does not exist.
    """
    from chirp_api.db import SessionLocal
    from chirp_api.db.models import User

    with SessionLocal() as session:
        return session.execute(
            select(User.banned_at).where(User.id == user_id)
        ).scalar_one_or_none() is not None


def validate_session_token(token: str) -> dict:
    """Validate a session token and return the auth context.

    Returns dict with userId, username, role.
    Raises Exception if token is invalid or expired.
    """
    assert isinstance(token, str), "Token must be a string"
    assert len(token) > 0, "Token must not be empty"

    try:
        decoded = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        result = {
            "user_id": decoded["userId"],
            "username": decoded["username"],
            "role": decoded["role"],
        }
        assert result["user_id"], "Token must contain userId"
        assert result["username"], "Token must contain username"
        assert result["role"], "Token must contain role"

        # Account status is the database's truth, not the token's. A token
        # minted before a ban (valid up to 7 days) must stop working the
        # moment the account is banned, since logout is stateless and there
        # is no server-side session to revoke.
        if _is_user_banned(result["user_id"]):
            raise Exception("Invalid or expired session token")

        return result
    except jwt.ExpiredSignatureError:
        raise Exception("Invalid or expired session token")
    except jwt.InvalidTokenError:
        raise Exception("Invalid or expired session token")
    except KeyError:
        raise Exception("Invalid or expired session token")


def create_session_token(
    user_id: str, username: str, role: str, expires_in_seconds: int = TOKEN_EXPIRY_SECONDS
) -> str:
    """Create a session token from user info.

    Returns JWT string.
    """
    assert isinstance(user_id, str) and len(user_id) > 0, "user_id must be a non-empty string"
    assert isinstance(username, str) and len(username) > 0, "username must be a non-empty string"
    assert role in ("user", "admin", "moderator"), f"Invalid role: {role}"

    payload = {
        "userId": user_id,
        "username": username,
        "role": role,
        "exp": int(time.time()) + expires_in_seconds,
    }

    token = jwt.encode(payload, JWT_SECRET, algorithm="HS256")
    assert isinstance(token, str), "Encoded token must be a string"
    return token


def require_auth(token: str | None) -> dict:
    """Require authentication. Raises Exception if token is missing or invalid.

    Returns auth context dict with userId, username, role.
    """
    if not token:
        raise Exception("Authentication required")
    return validate_session_token(token)


def _lookup_role(user_id: str) -> str | None:
    """Fetch the authoritative role for a user from the database.

    Imported lazily to avoid a circular import between middleware and db.
    Returns None if the user does not exist.
    """
    from chirp_api.db import SessionLocal
    from chirp_api.db.models import User

    with SessionLocal() as session:
        return session.execute(select(User.role).where(User.id == user_id)).scalar_one_or_none()


def require_admin(context: dict) -> None:
    """Require admin or moderator role. Raises Exception if not authorized.

    The role is read from the database rather than the JWT claim so that a
    caller cannot escalate privileges by minting a token with role="admin".
    """
    assert isinstance(context, dict), "Context must be a dict"
    role = _lookup_role(context.get("user_id", ""))
    if role not in ("admin", "moderator"):
        raise Exception("Admin access required")


def require_super_admin(context: dict) -> None:
    """Require admin role specifically. Raises Exception if not authorized.

    Like require_admin, role is read from the database, not the JWT claim.
    """
    assert isinstance(context, dict), "Context must be a dict"
    role = _lookup_role(context.get("user_id", ""))
    if role != "admin":
        raise Exception("Super admin access required")
