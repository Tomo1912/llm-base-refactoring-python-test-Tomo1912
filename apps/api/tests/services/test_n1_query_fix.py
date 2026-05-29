"""Test to verify N+1 query problem is fixed with batch loading.

Measures query count for feed/post/bookmark operations to ensure they scale O(1) with post count.
"""

from sqlalchemy import event
from sqlalchemy.orm import Session

from chirp_api.db.models import Follow, Post, User
from chirp_api.services.feed_service import get_home_feed, get_explore_feed
from chirp_api.services.posts_service import get_posts
from chirp_api.services.bookmarks_service import get_bookmarked_posts, toggle_bookmark
from chirp_api.services.utils import generate_id, hash_password


def count_queries(session: Session, func):
    """Count the number of SQL queries executed during func()."""
    query_count = []

    def receive_after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        query_count.append(1)

    event.listen(conn := session.get_bind(), "after_cursor_execute", receive_after_cursor_execute)
    try:
        result = func()
    finally:
        event.remove(conn, "after_cursor_execute", receive_after_cursor_execute)
    return result, len(query_count)


def test_home_feed_query_count(session):
    """Verify get_home_feed uses batch loading (O(1) queries relative to post count)."""
    # Setup: Create user, follow another user, create 5 posts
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

    # Create follow
    follow = Follow(id=generate_id(), follower_id=user1.id, following_id=user2.id)
    session.add(follow)
    session.commit()

    # Create 5 posts
    for i in range(5):
        post = Post(
            id=generate_id(),
            content=f"Post {i}",
            author_id=user2.id,
        )
        session.add(post)
    session.commit()

    # Measure query count
    _, query_count = count_queries(session, lambda: get_home_feed(session, user1.id, limit=5))

    # Should be: 1 (follows) + 1 (posts) + 1 (like_counts) + 1 (comment_counts) + 1 (user_likes) = 5
    # NOT 1 + 1 + 5*3 = 17 (with N+1 problem)
    assert query_count <= 10, f"get_home_feed with 5 posts used {query_count} queries (N+1 detected)"


def test_explore_feed_query_count(session):
    """Verify get_explore_feed uses batch loading."""
    user = User(
        id=generate_id(),
        email="user@test.com",
        username="user",
        display_name="Test User",
        password_hash=hash_password("pass"),
    )
    session.add(user)
    session.commit()

    # Create 5 posts
    for i in range(5):
        post = Post(id=generate_id(), content=f"Post {i}", author_id=user.id)
        session.add(post)
    session.commit()

    # Measure query count
    _, query_count = count_queries(session, lambda: get_explore_feed(session, limit=5, user_id=user.id))

    # Should be constant (~5 queries) regardless of post count
    assert query_count <= 10, f"get_explore_feed with 5 posts used {query_count} queries (N+1 detected)"


def test_get_posts_query_count(session):
    """Verify get_posts uses batch loading."""
    user = User(
        id=generate_id(),
        email="user@test.com",
        username="user",
        display_name="Test User",
        password_hash=hash_password("pass"),
    )
    session.add(user)
    session.commit()

    for i in range(5):
        post = Post(id=generate_id(), content=f"Post {i}", author_id=user.id)
        session.add(post)
    session.commit()

    _, query_count = count_queries(session, lambda: get_posts(session, limit=5, user_id=user.id))
    assert query_count <= 10, f"get_posts with 5 posts used {query_count} queries (N+1 detected)"


def test_bookmarked_posts_query_count(session):
    """Verify get_bookmarked_posts uses batch loading (was worst offender: 4+ queries per post)."""
    user = User(
        id=generate_id(),
        email="user@test.com",
        username="user",
        display_name="Test User",
        password_hash=hash_password("pass"),
    )
    author = User(
        id=generate_id(),
        email="author@test.com",
        username="author",
        display_name="Author",
        password_hash=hash_password("pass"),
    )
    session.add_all([user, author])
    session.commit()

    # Create 5 posts and bookmark them
    for i in range(5):
        post = Post(id=generate_id(), content=f"Post {i}", author_id=author.id)
        session.add(post)
        session.commit()
        toggle_bookmark(session, post.id, user.id)

    # Measure query count
    _, query_count = count_queries(
        session, lambda: get_bookmarked_posts(session, user.id, requester_id=user.id, limit=5)
    )

    # Before fix: 1 (bookmarks) + 5 posts + 5*4 (like/comment counts) = 26 queries
    # After fix: 1 (bookmarks) + 1 (posts) + 1 (likes) + 1 (comments) + 1 (user_likes) = 5 queries
    assert query_count <= 10, f"get_bookmarked_posts with 5 posts used {query_count} queries (N+1 detected)"
