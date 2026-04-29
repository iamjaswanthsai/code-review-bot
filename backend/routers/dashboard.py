"""
Dashboard Router.

Provides API endpoints for the review history dashboard.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from backend.models.database import review_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/reviews")
async def get_reviews(limit: int = 50, offset: int = 0):
    """Get paginated review history."""
    reviews = review_db.get_reviews(limit=limit, offset=offset)
    return {
        "reviews": [r.model_dump() for r in reviews],
        "limit": limit,
        "offset": offset,
    }


@router.get("/stats")
async def get_stats():
    """Get aggregate review statistics."""
    stats = review_db.get_stats()
    repo_stats = review_db.get_repo_stats()
    return {
        "overall": stats,
        "per_repo": repo_stats,
    }
