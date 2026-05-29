"""Bookmarks service for Chirp API."""

from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session

from chirp_api.db.models import Bookmark, Post, User
from chirp_api.services.utils import generate_id, get_post_counts_batch


def toggle_bookmark(session: Session, post_id: str, user_id: str) -> dict:
    """Toggle bookmark for a post.

    Returns dict with bookmarked boolean.
    Raises Exception if post not found.
    """
    assert isinstance(post_id, str) and len(post_id) > 0, "post_id must be non-empty"
    assert isinstance(user_id, str) and len(user_id) > 0, "user_id must be non-empty"

    # Verify post exists
    post = session.execute(select(Post).where(Post.id == post_id)).scalar_one_or_none()

    if not post:
        raise Exception("Post not found")

    # Check if already bookmarked
    existing_bookmark = session.execute(
        select(Bookmark).where(and_(Bookmark.post_id == post_id, Bookmark.user_id == user_id))
    ).scalar_one_or_none()

    if existing_bookmark:
        # Remove bookmark
        session.delete(existing_bookmark)
        session.commit()
        return {"bookmarked": False}
    else:
        # Add bookmark
        bookmark = Bookmark(
            id=generate_id(),
            post_id=post_id,
            user_id=user_id,
        )
        session.add(bookmark)
        session.commit()
        return {"bookmarked": True}


def get_bookmark_status(session: Session, post_id: str, user_id: str) -> dict:
    """Check if a user has bookmarked a post.

    Returns dict with bookmarked boolean.
    """
    bookmark = session.execute(
        select(Bookmark).where(and_(Bookmark.post_id == post_id, Bookmark.user_id == user_id))
    ).scalar_one_or_none()

    return {"bookmarked": bookmark is not None}


def get_bookmarked_posts(
    session: Session,
    user_id: str,
    requester_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list:
    """Get all bookmarked posts for a user with pagination.

    Returns list of post dicts.
    """
    assert isinstance(user_id, str) and len(user_id) > 0, "user_id must be non-empty"
    assert limit > 0 and limit <= 100, "Limit must be between 1 and 100"
    assert offset >= 0, "Offset must be non-negative"

    # Get bookmarked post IDs
    bookmarked_posts = session.execute(
        select(Bookmark.post_id, Bookmark.created_at)
        .where(Bookmark.user_id == user_id)
        .order_by(desc(Bookmark.created_at))
        .limit(limit)
        .offset(offset)
    ).all()

    if len(bookmarked_posts) == 0:
        return []

    post_ids = [post_id for post_id, _ in bookmarked_posts]

    # Batch-fetch all post data and counts in 3 queries total (instead of 4+ per post)
    results = session.execute(
        select(Post, User)
        .outerjoin(User, Post.author_id == User.id)
        .where(Post.id.in_(post_ids))
    ).all()

    # Build a mapping of post_id -> (post, author)
    post_data = {post.id: (post, author) for post, author in results}

    # Batch-fetch all counts
    all_counts = get_post_counts_batch(session, post_ids, requester_id)

    # Build response list, maintaining order from bookmarks
    posts_with_details = []
    for bookmark_post_id, _ in bookmarked_posts:
        if bookmark_post_id not in post_data:
            continue  # Skip deleted posts

        post, author = post_data[bookmark_post_id]
        counts = all_counts[bookmark_post_id]

        posts_with_details.append(
            {
                "id": post.id,
                "content": post.content,
                "created_at": post.created_at,
                "updated_at": post.updated_at,
                "author": {
                    "id": author.id if author else None,
                    "username": author.username if author else None,
                    "display_name": author.display_name if author else None,
                    "avatar_url": author.avatar_url if author else None,
                },
                **counts,
            }
        )

    return posts_with_details
