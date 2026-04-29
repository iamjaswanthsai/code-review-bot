"""
GitHub Client Service.

Handles all interactions with the GitHub API:
- Fetching PR diffs
- Posting inline review comments
- Posting summary reviews
"""

from __future__ import annotations

import logging
from typing import Optional

from github import Github, GithubException
from github.PullRequest import PullRequest

from backend.config import settings
from backend.models.schemas import PRInfo, ReviewComment, ReviewResult

logger = logging.getLogger(__name__)


class GitHubClient:
    """Wrapper around PyGithub for code review operations."""

    def __init__(self, token: Optional[str] = None):
        """Initialize with a Personal Access Token or GitHub App credentials."""
        self._token = token or settings.GITHUB_TOKEN
        if not self._token:
            raise ValueError(
                "GitHub token is required. Set GITHUB_TOKEN in your .env file."
            )
        self._github = Github(self._token)

    def get_pr_info(self, repo_full_name: str, pr_number: int) -> PRInfo:
        """Fetch PR metadata."""
        repo = self._github.get_repo(repo_full_name)
        pr = repo.get_pull(pr_number)

        return PRInfo(
            repo_full_name=repo_full_name,
            pr_number=pr_number,
            title=pr.title,
            author=pr.user.login,
            base_branch=pr.base.ref,
            head_branch=pr.head.ref,
            diff_url=pr.diff_url,
        )

    def get_pr_diff(self, repo_full_name: str, pr_number: int) -> list[dict]:
        """
        Fetch the file diffs for a PR.

        Returns a list of dicts, one per changed file:
        {
            "filename": str,
            "status": str (added, modified, removed, renamed),
            "patch": str (unified diff),
            "additions": int,
            "deletions": int,
        }
        """
        repo = self._github.get_repo(repo_full_name)
        pr = repo.get_pull(pr_number)
        files = pr.get_files()

        diffs = []
        for f in files:
            diffs.append({
                "filename": f.filename,
                "status": f.status,
                "patch": f.patch or "",
                "additions": f.additions,
                "deletions": f.deletions,
                "previous_filename": f.previous_filename,
            })

        logger.info(
            f"Fetched {len(diffs)} file diffs for "
            f"{repo_full_name}#{pr_number}"
        )
        return diffs

    def post_review(
        self,
        repo_full_name: str,
        pr_number: int,
        result: ReviewResult,
    ) -> None:
        """
        Post the review to GitHub as inline comments + summary.

        Creates a proper PR review with:
        - Inline comments on specific lines
        - A summary body with overall assessment
        """
        repo = self._github.get_repo(repo_full_name)
        pr = repo.get_pull(pr_number)

        # Build the summary body
        summary_body = self._build_summary_body(result)

        # Build inline comments
        comments = []
        commit = pr.get_commits().reversed[0]  # Latest commit

        for file_analysis in result.file_analyses:
            for comment in file_analysis.comments:
                body = self._format_comment(comment)
                comments.append({
                    "path": comment.file,
                    "line": comment.line,
                    "body": body,
                })

        # Determine review event
        if result.overall_assessment == "approve":
            event = "APPROVE"
        elif result.overall_assessment == "request_changes":
            event = "REQUEST_CHANGES"
        else:
            event = "COMMENT"

        try:
            # Post as a PR review (not individual comments)
            if comments:
                pr.create_review(
                    commit=commit,
                    body=summary_body,
                    event=event,
                    comments=[
                        {
                            "path": c["path"],
                            "position": c["line"],  # line in the diff
                            "body": c["body"],
                        }
                        for c in comments
                    ],
                )
            else:
                # No inline comments, just post the summary
                pr.create_review(
                    body=summary_body,
                    event=event,
                )

            logger.info(
                f"Posted review to {repo_full_name}#{pr_number}: "
                f"{event} with {len(comments)} inline comments"
            )

        except GithubException as e:
            logger.error(f"Failed to post review: {e}")
            # Fallback: post as a regular comment
            pr.create_issue_comment(summary_body)
            logger.info("Fell back to posting as issue comment")

    def _build_summary_body(self, result: ReviewResult) -> str:
        """Build the markdown summary body for the review."""
        # Emoji based on assessment
        if result.overall_assessment == "approve":
            header = "✅ **AI Code Review: Approved**"
        elif result.overall_assessment == "request_changes":
            header = "⚠️ **AI Code Review: Changes Requested**"
        else:
            header = "💬 **AI Code Review: Comments**"

        body = f"""{header}

{result.summary}

---

### 📊 Issue Breakdown

| Severity | Count |
|----------|-------|
| 🔴 Critical | {result.critical_count} |
| 🟡 Warning | {result.warning_count} |
| 🔵 Info | {result.info_count} |
| **Total** | **{result.total_issues}** |

---

<details>
<summary>💰 Cost & Usage</summary>

- Tokens used: {result.tokens_used:,}
- Estimated cost: ${result.estimated_cost_usd:.4f}

</details>

---
*🤖 Powered by AI Code Review Bot — [Gemini {settings.GEMINI_MODEL}]*
"""
        return body

    def _format_comment(self, comment: ReviewComment) -> str:
        """Format a single inline comment with severity badge."""
        severity_emoji = {
            "critical": "🔴",
            "warning": "🟡",
            "info": "🔵",
            "style": "✨",
        }
        category_emoji = {
            "bug": "🐛",
            "security": "🔒",
            "performance": "⚡",
            "best_practice": "📝",
            "style": "🎨",
            "maintainability": "🏗️",
            "error_handling": "🛡️",
        }

        emoji = severity_emoji.get(comment.severity.value, "💬")
        cat_emoji = category_emoji.get(comment.category.value, "")

        body = f"{emoji} **{comment.severity.value.upper()}** {cat_emoji} *{comment.category.value.replace('_', ' ').title()}*\n\n{comment.message}"

        if comment.suggestion:
            body += f"\n\n**Suggested fix:**\n```suggestion\n{comment.suggestion}\n```"

        return body


# Singleton
github_client = GitHubClient() if settings.GITHUB_TOKEN else None
