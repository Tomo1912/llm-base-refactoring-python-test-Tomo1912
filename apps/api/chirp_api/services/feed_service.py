"""Feed service for Chirp API."""

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from chirp_api.db.models import Follow, Post, User
from chirp_api.services.utils import get_post_counts_batch


def get_home_feed(
    session: Session,
    user_id: str,
    limit: int = 20,
    offset: int = 0,
) -> list:
    """Get home feed: posts from followed users + own posts.

    Returns list of post dicts.
    """
    assert isinstance(user_id, str) and len(user_id) > 0, "user_id must be non-empty"
    assert limit > 0 and limit <= 100, "Limit must be between 1 and 100"
    assert offset >= 0, "Offset must be non-negative"

    # Get users that the current user follows
    following = (
        session.execute(select(Follow.following_id).where(Follow.follower_id == user_id))
        .scalars()
        .all()
    )

    following_ids = list(following)

    # Include the user's own posts as well
    user_ids = [*following_ids, user_id]

    if len(user_ids) == 0:
        return []

    results = session.execute(
        select(Post, User)
        .outerjoin(User, Post.author_id == User.id)
        .where(Post.author_id.in_(user_ids))
        .order_by(desc(Post.created_at))
        .limit(limit)
        .offset(offset)
    ).all()

    # Batch-fetch counts for all posts in one query (instead of 3 per post)
    post_ids = [post.id for post, _ in results]
    all_counts = get_post_counts_batch(session, post_ids, user_id)

    # Build response list
    posts_with_counts = []
    for post, author in results:
        counts = all_counts[post.id]
        posts_with_counts.append(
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

    return posts_with_counts


def get_explore_feed(
    session: Session,
    limit: int = 20,
    offset: int = 0,
    user_id: str | None = None,
) -> list:
    """Get explore feed: all posts ordered by recency.

    Returns list of post dicts.
    """
    assert limit > 0 and limit <= 100, "Limit must be between 1 and 100"
    assert offset >= 0, "Offset must be non-negative"

    results = session.execute(
        select(Post, User)
        .outerjoin(User, Post.author_id == User.id)
        .order_by(desc(Post.created_at))
        .limit(limit)
        .offset(offset)
    ).all()

    # Batch-fetch counts for all posts in one query (instead of 3 per post)
    post_ids = [post.id for post, _ in results]
    all_counts = get_post_counts_batch(session, post_ids, user_id)

    # Build response list
    posts_with_counts = []
    for post, author in results:
        counts = all_counts[post.id]
        posts_with_counts.append(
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

    return posts_with_counts
