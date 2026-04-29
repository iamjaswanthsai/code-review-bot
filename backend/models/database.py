"""
Review Database.

SQLite-backed storage for review history, used by the dashboard.
"""

from __future__ import annotations

import sqlite3
import logging
from datetime import datetime, timezone
from pathlib import Path

from backend.config import settings
from backend.models.schemas import ReviewRecord

logger = logging.getLogger(__name__)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repo TEXT NOT NULL,
    pr_number INTEGER NOT NULL,
    pr_title TEXT NOT NULL,
    author TEXT NOT NULL,
    overall_assessment TEXT NOT NULL,
    total_issues INTEGER DEFAULT 0,
    critical_count INTEGER DEFAULT 0,
    warning_count INTEGER DEFAULT 0,
    info_count INTEGER DEFAULT 0,
    tokens_used INTEGER DEFAULT 0,
    estimated_cost_usd REAL DEFAULT 0.0,
    created_at TEXT NOT NULL
);
"""


class ReviewDB:
    """Simple SQLite database for storing review records."""

    def __init__(self, db_path: Path = settings.DB_PATH):
        self._db_path = db_path
        self._init_db()

    def _init_db(self):
        """Initialize the database and create tables if needed."""
        conn = sqlite3.connect(str(self._db_path))
        conn.execute(CREATE_TABLE_SQL)
        conn.commit()
        conn.close()
        logger.info(f"Review database initialized at {self._db_path}")

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def save_review(self, record: ReviewRecord) -> int:
        """Save a review record and return its ID."""
        conn = self._get_conn()
        cursor = conn.execute(
            """INSERT INTO reviews 
            (repo, pr_number, pr_title, author, overall_assessment,
             total_issues, critical_count, warning_count, info_count,
             tokens_used, estimated_cost_usd, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                record.repo, record.pr_number, record.pr_title,
                record.author, record.overall_assessment,
                record.total_issues, record.critical_count,
                record.warning_count, record.info_count,
                record.tokens_used, record.estimated_cost_usd,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
        review_id = cursor.lastrowid
        conn.close()
        return review_id

    def get_reviews(self, limit: int = 50, offset: int = 0) -> list[ReviewRecord]:
        """Get recent reviews, newest first."""
        conn = self._get_conn()
        rows = conn.execute(
            "SELECT * FROM reviews ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        conn.close()

        return [ReviewRecord(**dict(row)) for row in rows]

    def get_stats(self) -> dict:
        """Get aggregate statistics."""
        conn = self._get_conn()
        row = conn.execute(
            """SELECT 
                COUNT(*) as total_reviews,
                COALESCE(SUM(total_issues), 0) as total_issues,
                COALESCE(SUM(critical_count), 0) as total_critical,
                COALESCE(SUM(tokens_used), 0) as total_tokens,
                COALESCE(SUM(estimated_cost_usd), 0) as total_cost
            FROM reviews"""
        ).fetchone()
        conn.close()

        return dict(row) if row else {}

    def get_repo_stats(self) -> list[dict]:
        """Get per-repo statistics."""
        conn = self._get_conn()
        rows = conn.execute(
            """SELECT 
                repo,
                COUNT(*) as review_count,
                SUM(total_issues) as total_issues,
                SUM(critical_count) as critical_issues,
                SUM(tokens_used) as tokens_used
            FROM reviews 
            GROUP BY repo 
            ORDER BY review_count DESC"""
        ).fetchall()
        conn.close()

        return [dict(r) for r in rows]


# Singleton
review_db = ReviewDB()
