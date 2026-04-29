"""
Pydantic models for the Code Review Bot.
"""

from __future__ import annotations
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class Severity(str, Enum):
    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"
    STYLE = "style"


class Category(str, Enum):
    BUG = "bug"
    SECURITY = "security"
    PERFORMANCE = "performance"
    BEST_PRACTICE = "best_practice"
    STYLE = "style"
    MAINTAINABILITY = "maintainability"
    ERROR_HANDLING = "error_handling"


class ReviewComment(BaseModel):
    """A single inline review comment."""
    file: str = Field(..., description="File path in the repo")
    line: int = Field(..., description="Line number to comment on")
    severity: Severity
    category: Category
    message: str = Field(..., description="The review comment")
    suggestion: Optional[str] = Field(None, description="Suggested code fix")


class FileAnalysis(BaseModel):
    """Analysis result for a single file."""
    file: str
    language: str
    lines_changed: int
    comments: list[ReviewComment] = Field(default_factory=list)


class ReviewResult(BaseModel):
    """Complete review result for a pull request."""
    overall_assessment: str = Field(..., description="approve, request_changes, or comment")
    summary: str = Field(..., description="High-level summary of the review")
    file_analyses: list[FileAnalysis] = Field(default_factory=list)
    total_issues: int = 0
    critical_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    tokens_used: int = 0
    estimated_cost_usd: float = 0.0


class PRInfo(BaseModel):
    """Pull request information."""
    repo_full_name: str
    pr_number: int
    title: str
    author: str
    base_branch: str
    head_branch: str
    diff_url: str


class ReviewRecord(BaseModel):
    """A saved review record for the dashboard."""
    id: Optional[int] = None
    repo: str
    pr_number: int
    pr_title: str
    author: str
    overall_assessment: str
    total_issues: int
    critical_count: int
    warning_count: int
    info_count: int
    tokens_used: int
    estimated_cost_usd: float
    created_at: Optional[str] = None
