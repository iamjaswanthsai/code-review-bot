"""Smoke tests for the Pydantic schemas (no external services needed)."""

import pytest
from pydantic import ValidationError

from backend.models.schemas import (
    Category,
    FileAnalysis,
    ReviewComment,
    ReviewResult,
    Severity,
)


def test_severity_and_category_values():
    assert Severity.CRITICAL.value == "critical"
    assert {c.value for c in Category} == {
        "bug",
        "security",
        "performance",
        "best_practice",
        "style",
        "maintainability",
        "error_handling",
    }


def test_review_comment_defaults_suggestion_to_none():
    comment = ReviewComment(
        file="main.py",
        line=10,
        severity=Severity.WARNING,
        category=Category.SECURITY,
        message="Example issue",
    )
    assert comment.suggestion is None


def test_review_comment_rejects_unknown_severity():
    with pytest.raises(ValidationError):
        ReviewComment(
            file="main.py",
            line=10,
            severity="blocker",
            category=Category.BUG,
            message="Example issue",
        )


def test_review_result_defaults_are_zeroed():
    result = ReviewResult(overall_assessment="comment", summary="Looks fine.")
    assert result.file_analyses == []
    assert result.total_issues == 0
    assert result.tokens_used == 0
    assert result.estimated_cost_usd == 0.0


def test_file_analysis_collects_comments():
    analysis = FileAnalysis(file="main.py", language="python", lines_changed=3)
    analysis.comments.append(
        ReviewComment(
            file="main.py",
            line=1,
            severity=Severity.INFO,
            category=Category.STYLE,
            message="Nit",
            suggestion="rename",
        )
    )
    assert len(analysis.comments) == 1
    assert analysis.comments[0].suggestion == "rename"
