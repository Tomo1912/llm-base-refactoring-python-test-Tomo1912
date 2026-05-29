"""Tests for bookmarks service."""

import pytest

from chirp_api.db.models import Bookmark, Post, User
from chirp_api.services.bookmarks_service import (
    toggle_bookmark,
    get_bookmark_status,
    get_bookmarked_posts,
)
from chirp_api.services.utils import generate_id, hash_password


@pytest.fixture
def setup_users_and_posts(session):
    """Create test users and posts."""
    user1 = User(
        id=generate_id(),
        email="user1@test.com",
        username="user1",
        display_name="User 1",
        password_hash=hash_password("pass"),
    )
    user2 = User(
        id=generate_id(),
        email="user2@test.com",
        username="user2",
        display_name="User 2",
        password_hash=hash_password("pass"),
    )
    session.add_all([user1, user2])
    session.commit()

    post1 = Post(id=generate_id(), content="Post 1", author_id=user1.id)
    post2 = Post(id=generate_id(), content="Post 2", author_id=user1.id)
    post3 = Post(id=generate_id(), content="Post 3", author_id=user1.id)
    session.add_all([post1, post2, post3])
    session.commit()

    return user1, user2, [post1, post2, post3]


def test_toggle_bookmark_add(session, setup_users_and_posts):
    """Test adding a bookmark."""
    user1, user2, posts = setup_users_and_posts

    result = toggle_bookmark(session, posts[0].id, user2.id)

    assert result["bookmarked"] is True
    bookmark = session.query(Bookmark).filter_by(post_id=posts[0].id, user_id=user2.id).first()
    assert bookmark is not None


def test_toggle_bookmark_remove(session, setup_users_and_posts):
    """Test removing a bookmark."""
    user1, user2, posts = setup_users_and_posts

    # Add bookmark
    toggle_bookmark(session, posts[0].id, user2.id)

    # Remove bookmark
    result = toggle_bookmark(session, posts[0].id, user2.id)

    assert result["bookmarked"] is False
    bookmark = session.query(Bookmark).filter_by(post_id=posts[0].id, user_id=user2.id).first()
    assert bookmark is None


def test_toggle_bookmark_post_not_found(session, setup_users_and_posts):
    """Test toggling bookmark for non-existent post."""
    user1, user2, posts = setup_users_and_posts

    with pytest.raises(Exception, match="Post not found"):
        toggle_bookmark(session, "nonexistent-post", user2.id)


def test_get_bookmark_status_bookmarked(session, setup_users_and_posts):
    """Test checking bookmark status when bookmarked."""
    user1, user2, posts = setup_users_and_posts

    toggle_bookmark(session, posts[0].id, user2.id)
    result = get_bookmark_status(session, posts[0].id, user2.id)

    assert result["bookmarked"] is True


def test_get_bookmark_status_not_bookmarked(session, setup_users_and_posts):
    """Test checking bookmark status when not bookmarked."""
    user1, user2, posts = setup_users_and_posts

    result = get_bookmark_status(session, posts[0].id, user2.id)

    assert result["bookmarked"] is False


def test_get_bookmarked_posts(session, setup_users_and_posts):
    """Test retrieving bookmarked posts."""
    user1, user2, posts = setup_users_and_posts

    # Bookmark 2 posts
    toggle_bookmark(session, posts[0].id, user2.id)
    toggle_bookmark(session, posts[1].id, user2.id)

    result = get_bookmarked_posts(session, user2.id, requester_id=user2.id)

    assert len(result) == 2
    result_ids = {r["id"] for r in result}
    assert posts[0].id in result_ids
    assert posts[1].id in result_ids


def test_get_bookmarked_posts_empty(session, setup_users_and_posts):
    """Test retrieving bookmarked posts when none exist."""
    user1, user2, posts = setup_users_and_posts

    result = get_bookmarked_posts(session, user2.id)

    assert len(result) == 0


def test_get_bookmarked_posts_with_counts(session, setup_users_and_posts):
    """Test that bookmarked posts include like/comment counts."""
    user1, user2, posts = setup_users_and_posts

    toggle_bookmark(session, posts[0].id, user2.id)
    result = get_bookmarked_posts(session, user2.id, requester_id=user2.id)

    assert len(result) == 1
    post_data = result[0]
    assert "like_count" in post_data
    assert "comment_count" in post_data
    assert "is_liked" in post_data
    assert isinstance(post_data["like_count"], int)
    assert isinstance(post_data["comment_count"], int)
    assert isinstance(post_data["is_liked"], bool)
