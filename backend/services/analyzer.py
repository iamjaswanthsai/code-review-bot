"""
AI Code Analyzer Service.

Uses Google Gemini to analyze code diffs and produce structured review comments
with categorized feedback (bugs, security, performance, style).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import google.generativeai as genai

from backend.config import settings
from backend.services.diff_parser import FileDiff
from backend.models.schemas import (
    ReviewComment, FileAnalysis, ReviewResult,
    Severity, Category,
)

logger = logging.getLogger(__name__)

genai.configure(api_key=settings.GEMINI_API_KEY)

SYSTEM_PROMPT = """You are an expert senior software engineer performing a thorough code review.
You analyze code diffs from pull requests and provide actionable, specific feedback.

Your review should cover:
1. **Bugs** (🐛): Logic errors, off-by-one errors, null pointer issues, race conditions
2. **Security** (🔒): SQL injection, XSS, hardcoded secrets, insecure operations
3. **Performance** (⚡): Inefficient algorithms, N+1 queries, memory leaks, unnecessary computations
4. **Best Practices** (📝): SOLID violations, code smells, missing error handling
5. **Style** (🎨): Naming conventions, code organization, documentation gaps
6. **Error Handling** (🛡️): Missing try/catch, unvalidated inputs, silent failures

Rules:
- Only comment on CHANGED lines (additions), not existing code or removed lines.
- Be specific: reference exact line numbers and variable names.
- Provide suggested fixes when possible.
- Don't nitpick trivial formatting unless it impacts readability.
- Prioritize critical issues over style suggestions.
- Be constructive and educational, not condescending.
"""

FILE_REVIEW_PROMPT = """Review the following code diff for the file `{filename}` ({language}).

The diff shows:
- Lines starting with `+` are ADDED (review these)
- Lines starting with `-` are REMOVED (for context only)
- Lines starting with ` ` are UNCHANGED context

```diff
{diff_content}
```

Analyze ONLY the added/changed lines. Respond with a JSON object:
{{
    "comments": [
        {{
            "line": <line_number_in_new_file>,
            "severity": "critical" | "warning" | "info" | "style",
            "category": "bug" | "security" | "performance" | "best_practice" | "style" | "maintainability" | "error_handling",
            "message": "<clear, specific explanation of the issue>",
            "suggestion": "<suggested code fix or null if not applicable>"
        }}
    ]
}}

If the code looks good with no issues, return: {{"comments": []}}
Respond with ONLY the JSON object, no other text.
"""

SUMMARY_PROMPT = """Given the following code review results for a pull request, write a concise summary.

PR Title: {pr_title}
Files reviewed: {files_reviewed}
Total issues found: {total_issues}
Critical: {critical}, Warnings: {warnings}, Info: {info}

File-by-file breakdown:
{file_summaries}

Write a 2-3 paragraph summary that:
1. Gives an overall assessment of the code quality
2. Highlights the most important issues (if any)
3. Notes any patterns across files

Also determine the overall assessment:
- "approve" if no critical issues and few warnings
- "request_changes" if there are critical issues or multiple warnings
- "comment" if there are only minor suggestions

Respond with JSON:
{{
    "summary": "<your summary text>",
    "overall_assessment": "approve" | "request_changes" | "comment"
}}
"""


class CodeAnalyzer:
    """Analyzes code diffs using Gemini and produces structured review feedback."""

    def __init__(self):
        self._model = genai.GenerativeModel(
            model_name=settings.GEMINI_MODEL,
            system_instruction=SYSTEM_PROMPT,
        )
        self._total_tokens = 0

    def analyze_file(self, file_diff: FileDiff) -> FileAnalysis:
        """
        Analyze a single file diff and return structured comments.

        Args:
            file_diff: Parsed file diff with hunks and line info.

        Returns:
            FileAnalysis with categorized review comments.
        """
        analysis = FileAnalysis(
            file=file_diff.filename,
            language=file_diff.language,
            lines_changed=file_diff.additions + file_diff.deletions,
        )

        # Skip non-reviewable files
        if file_diff.language == "unknown" or file_diff.status == "removed":
            return analysis

        # Skip if no meaningful changes
        if not file_diff.raw_patch or file_diff.additions == 0:
            return analysis

        # Truncate very large diffs
        diff_content = file_diff.context_with_changes
        if len(diff_content) > settings.MAX_DIFF_SIZE_CHARS:
            diff_content = diff_content[:settings.MAX_DIFF_SIZE_CHARS] + "\n... [truncated]"

        prompt = FILE_REVIEW_PROMPT.format(
            filename=file_diff.filename,
            language=file_diff.language,
            diff_content=diff_content,
        )

        try:
            response = self._model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.1,
                    max_output_tokens=4096,
                ),
            )

            # Track token usage
            if hasattr(response, 'usage_metadata'):
                self._total_tokens += (
                    getattr(response.usage_metadata, 'prompt_token_count', 0) +
                    getattr(response.usage_metadata, 'candidates_token_count', 0)
                )

            # Parse response
            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()

            data = json.loads(text)

            for c in data.get("comments", []):
                try:
                    comment = ReviewComment(
                        file=file_diff.filename,
                        line=c["line"],
                        severity=Severity(c["severity"]),
                        category=Category(c["category"]),
                        message=c["message"],
                        suggestion=c.get("suggestion"),
                    )
                    analysis.comments.append(comment)
                except (ValueError, KeyError) as e:
                    logger.warning(f"Skipping malformed comment: {e}")

            logger.info(
                f"Analyzed '{file_diff.filename}': "
                f"{len(analysis.comments)} issues found"
            )

        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse AI response for '{file_diff.filename}': {e}")
        except Exception as e:
            logger.error(f"Analysis failed for '{file_diff.filename}': {e}")

        return analysis

    def generate_summary(
        self,
        pr_title: str,
        file_analyses: list[FileAnalysis],
    ) -> tuple[str, str]:
        """
        Generate an overall review summary.

        Returns:
            Tuple of (summary_text, overall_assessment).
        """
        total = sum(len(fa.comments) for fa in file_analyses)
        critical = sum(
            1 for fa in file_analyses
            for c in fa.comments if c.severity == Severity.CRITICAL
        )
        warnings = sum(
            1 for fa in file_analyses
            for c in fa.comments if c.severity == Severity.WARNING
        )
        info = total - critical - warnings

        file_summaries = ""
        for fa in file_analyses:
            if fa.comments:
                issues = ", ".join(
                    f"{c.severity.value}:{c.category.value}" for c in fa.comments
                )
                file_summaries += f"- {fa.file}: {len(fa.comments)} issues ({issues})\n"
            else:
                file_summaries += f"- {fa.file}: No issues ✅\n"

        prompt = SUMMARY_PROMPT.format(
            pr_title=pr_title,
            files_reviewed=len(file_analyses),
            total_issues=total,
            critical=critical,
            warnings=warnings,
            info=info,
            file_summaries=file_summaries,
        )

        try:
            response = self._model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.2,
                    max_output_tokens=1024,
                ),
            )

            text = response.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()

            data = json.loads(text)
            return data.get("summary", ""), data.get("overall_assessment", "comment")

        except Exception as e:
            logger.error(f"Summary generation failed: {e}")
            # Fallback
            if critical > 0:
                assessment = "request_changes"
            elif warnings > 2:
                assessment = "request_changes"
            elif total == 0:
                assessment = "approve"
            else:
                assessment = "comment"

            return f"Reviewed {len(file_analyses)} files. Found {total} issues ({critical} critical, {warnings} warnings).", assessment

    def review_pr(
        self,
        pr_title: str,
        file_diffs: list[FileDiff],
    ) -> ReviewResult:
        """
        Perform a complete PR review.

        Args:
            pr_title: The PR title for context.
            file_diffs: List of parsed file diffs.

        Returns:
            Complete ReviewResult with all analyses and summary.
        """
        self._total_tokens = 0

        # Limit files to review
        reviewable = [
            fd for fd in file_diffs
            if fd.language != "unknown" and fd.status != "removed" and fd.additions > 0
        ][:settings.MAX_FILES_PER_REVIEW]

        # Analyze each file
        file_analyses = []
        for fd in reviewable:
            analysis = self.analyze_file(fd)
            file_analyses.append(analysis)

        # Generate summary
        summary, assessment = self.generate_summary(pr_title, file_analyses)

        # Count issues
        total = sum(len(fa.comments) for fa in file_analyses)
        critical = sum(
            1 for fa in file_analyses
            for c in fa.comments if c.severity == Severity.CRITICAL
        )
        warning = sum(
            1 for fa in file_analyses
            for c in fa.comments if c.severity == Severity.WARNING
        )

        # Estimate cost (Gemini 1.5 Pro pricing approximation)
        estimated_cost = self._total_tokens * 0.00000125  # ~$1.25/1M tokens

        result = ReviewResult(
            overall_assessment=assessment,
            summary=summary,
            file_analyses=file_analyses,
            total_issues=total,
            critical_count=critical,
            warning_count=warning,
            info_count=total - critical - warning,
            tokens_used=self._total_tokens,
            estimated_cost_usd=round(estimated_cost, 6),
        )

        logger.info(
            f"PR review complete: {assessment}, {total} issues, "
            f"{self._total_tokens} tokens, ${estimated_cost:.4f}"
        )

        return result
