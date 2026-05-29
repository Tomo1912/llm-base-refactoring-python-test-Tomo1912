"""Bookmarks service for Chirp API."""

from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import Session

from chirp_api.db.models import Bookmark, Comment, Like, Post, User
from chirp_api.services.utils import generate_id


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

    posts_with_details = []
    for bookmark_post_id, bookmark_created_at in bookmarked_posts:
        # Query 1: full post with author
        result = session.execute(
            select(Post, User)
            .outerjoin(User, Post.author_id == User.id)
            .where(Post.id == bookmark_post_id)
        ).first()

        if not result:
            continue

        post, author = result

        # Query 2: like count
        like_count = (
            session.execute(
                select(func.count()).select_from(Like).where(Like.post_id == post.id)
            ).scalar()
            or 0
        )

        # Query 3: comment count
        comment_count = (
            session.execute(
                select(func.count()).select_from(Comment).where(Comment.post_id == post.id)
            ).scalar()
            or 0
        )

        # Query 4: check if requester liked this post
        is_liked = False
        if requester_id:
            like_status = session.execute(
                select(Like).where(and_(Like.post_id == post.id, Like.user_id == requester_id))
            ).scalar_one_or_none()
            is_liked = like_status is not None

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
                "like_count": like_count,
                "comment_count": comment_count,
                "is_liked": is_liked,
            }
        )

    return posts_with_details
