"""
Webhook Router.

Handles GitHub webhook events for pull request reviews.
Also provides a manual review endpoint for testing without webhooks.
"""

from __future__ import annotations

import hmac
import hashlib
import logging

from fastapi import APIRouter, Request, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field

from backend.config import settings
from backend.services.github_client import GitHubClient
from backend.services.diff_parser import parse_pr_diffs
from backend.services.analyzer import CodeAnalyzer
from backend.models.database import review_db
from backend.models.schemas import ReviewRecord, ReviewResult

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["webhook"])


# ── Manual Review Endpoint (Primary — works without GitHub App) ──────

class ManualReviewRequest(BaseModel):
    """Request to manually trigger a code review."""
    repo: str = Field(..., description="Full repo name, e.g. 'owner/repo'")
    pr_number: int = Field(..., ge=1, description="Pull request number")
    post_to_github: bool = Field(
        default=False,
        description="Whether to post the review as GitHub comments",
    )


@router.post("/review")
async def manual_review(request: ManualReviewRequest):
    """
    Manually trigger a code review for a specific PR.

    This is the primary endpoint — works with just a GitHub token.
    Fetches the PR diff, analyzes it with Gemini, and optionally posts
    the review back to GitHub.
    """
    try:
        client = GitHubClient()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Fetch PR info and diff
    try:
        pr_info = client.get_pr_info(request.repo, request.pr_number)
        raw_diffs = client.get_pr_diff(request.repo, request.pr_number)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch PR: {e}")

    if not raw_diffs:
        return {"message": "No file changes found in this PR."}

    # Parse diffs
    file_diffs = parse_pr_diffs(raw_diffs)

    # Analyze
    analyzer = CodeAnalyzer()
    result = analyzer.review_pr(pr_info.title, file_diffs)

    # Post to GitHub if requested
    if request.post_to_github:
        try:
            client.post_review(request.repo, request.pr_number, result)
        except Exception as e:
            logger.error(f"Failed to post review to GitHub: {e}")

    # Save to database
    record = ReviewRecord(
        repo=request.repo,
        pr_number=request.pr_number,
        pr_title=pr_info.title,
        author=pr_info.author,
        overall_assessment=result.overall_assessment,
        total_issues=result.total_issues,
        critical_count=result.critical_count,
        warning_count=result.warning_count,
        info_count=result.info_count,
        tokens_used=result.tokens_used,
        estimated_cost_usd=result.estimated_cost_usd,
    )
    review_db.save_review(record)

    return {
        "overall_assessment": result.overall_assessment,
        "summary": result.summary,
        "total_issues": result.total_issues,
        "critical": result.critical_count,
        "warnings": result.warning_count,
        "info": result.info_count,
        "tokens_used": result.tokens_used,
        "estimated_cost": f"${result.estimated_cost_usd:.4f}",
        "files": [
            {
                "file": fa.file,
                "language": fa.language,
                "issues": len(fa.comments),
                "comments": [
                    {
                        "line": c.line,
                        "severity": c.severity.value,
                        "category": c.category.value,
                        "message": c.message,
                        "suggestion": c.suggestion,
                    }
                    for c in fa.comments
                ],
            }
            for fa in result.file_analyses
        ],
        "posted_to_github": request.post_to_github,
    }


# ── GitHub Webhook Endpoint ──────────────────────────────────────────

def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """Verify the GitHub webhook HMAC signature."""
    if not settings.GITHUB_WEBHOOK_SECRET:
        return True  # Skip verification if no secret configured

    expected = "sha256=" + hmac.new(
        settings.GITHUB_WEBHOOK_SECRET.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected, signature)


@router.post("/webhook")
async def github_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    GitHub webhook endpoint for automatic PR reviews.

    Listens for 'pull_request' events with actions: opened, synchronize.
    Processes the review asynchronously in the background.
    """
    # Verify signature
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")

    if not verify_webhook_signature(body, signature):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    # Parse event
    event = request.headers.get("X-GitHub-Event", "")

    if event == "ping":
        return {"message": "pong"}

    if event != "pull_request":
        return {"message": f"Ignoring event: {event}"}

    payload = await request.json()
    action = payload.get("action", "")

    # Only review on open or sync
    if action not in ("opened", "synchronize"):
        return {"message": f"Ignoring action: {action}"}

    # Extract PR info
    pr = payload["pull_request"]
    repo_name = payload["repository"]["full_name"]
    pr_number = pr["number"]

    logger.info(
        f"Received webhook: {repo_name}#{pr_number} ({action})"
    )

    # Process in background
    background_tasks.add_task(
        process_webhook_review, repo_name, pr_number
    )

    return {"message": f"Review queued for {repo_name}#{pr_number}"}


async def process_webhook_review(repo_full_name: str, pr_number: int):
    """Background task to process a webhook-triggered review."""
    try:
        client = GitHubClient()
        pr_info = client.get_pr_info(repo_full_name, pr_number)
        raw_diffs = client.get_pr_diff(repo_full_name, pr_number)

        file_diffs = parse_pr_diffs(raw_diffs)
        analyzer = CodeAnalyzer()
        result = analyzer.review_pr(pr_info.title, file_diffs)

        # Post review to GitHub
        client.post_review(repo_full_name, pr_number, result)

        # Save to database
        record = ReviewRecord(
            repo=repo_full_name,
            pr_number=pr_number,
            pr_title=pr_info.title,
            author=pr_info.author,
            overall_assessment=result.overall_assessment,
            total_issues=result.total_issues,
            critical_count=result.critical_count,
            warning_count=result.warning_count,
            info_count=result.info_count,
            tokens_used=result.tokens_used,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        review_db.save_review(record)

        logger.info(f"Webhook review complete for {repo_full_name}#{pr_number}")

    except Exception as e:
        logger.error(f"Webhook review failed for {repo_full_name}#{pr_number}: {e}")
