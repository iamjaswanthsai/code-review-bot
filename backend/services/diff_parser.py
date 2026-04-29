"""
Diff Parser Service.

Parses unified diff format into structured data for analysis.
Extracts changed lines, surrounding context, and file metadata.
"""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# File extension to language mapping
LANGUAGE_MAP = {
    ".py": "python", ".js": "javascript", ".ts": "typescript",
    ".jsx": "jsx", ".tsx": "tsx", ".java": "java", ".go": "go",
    ".rs": "rust", ".rb": "ruby", ".php": "php", ".c": "c",
    ".cpp": "cpp", ".h": "c", ".hpp": "cpp", ".cs": "csharp",
    ".swift": "swift", ".kt": "kotlin", ".scala": "scala",
    ".html": "html", ".css": "css", ".scss": "scss",
    ".sql": "sql", ".sh": "bash", ".yml": "yaml", ".yaml": "yaml",
    ".json": "json", ".xml": "xml", ".md": "markdown",
    ".dockerfile": "dockerfile", ".tf": "terraform",
}


@dataclass
class DiffHunk:
    """A single hunk within a diff (one @@ ... @@ section)."""
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[dict] = field(default_factory=list)
    # Each line: {"type": "add"|"remove"|"context", "content": str, "new_line": int|None, "old_line": int|None}


@dataclass
class FileDiff:
    """Parsed diff for a single file."""
    filename: str
    status: str  # added, modified, removed, renamed
    language: str
    additions: int
    deletions: int
    hunks: list[DiffHunk] = field(default_factory=list)
    raw_patch: str = ""

    @property
    def changed_lines_text(self) -> str:
        """Get only the added/modified lines as text for analysis."""
        lines = []
        for hunk in self.hunks:
            for line in hunk.lines:
                if line["type"] == "add":
                    lines.append(f"L{line['new_line']}: {line['content']}")
        return "\n".join(lines)

    @property
    def context_with_changes(self) -> str:
        """Get the full diff with context for analysis."""
        parts = []
        for hunk in self.hunks:
            parts.append(f"@@ Lines {hunk.new_start}-{hunk.new_start + hunk.new_count} @@")
            for line in hunk.lines:
                prefix = {"add": "+", "remove": "-", "context": " "}.get(line["type"], " ")
                line_num = line.get("new_line") or line.get("old_line") or ""
                parts.append(f"{prefix} {line_num:>4} | {line['content']}")
        return "\n".join(parts)


def detect_language(filename: str) -> str:
    """Detect programming language from file extension."""
    ext = Path(filename).suffix.lower()
    return LANGUAGE_MAP.get(ext, "unknown")


def parse_patch(filename: str, patch: str, status: str = "modified",
                additions: int = 0, deletions: int = 0) -> FileDiff:
    """
    Parse a unified diff patch into a structured FileDiff.

    Args:
        filename: The file path.
        patch: The unified diff patch string.
        status: File status (added, modified, removed, renamed).
        additions: Number of added lines.
        deletions: Number of deleted lines.

    Returns:
        A FileDiff with parsed hunks and line information.
    """
    language = detect_language(filename)
    diff = FileDiff(
        filename=filename,
        status=status,
        language=language,
        additions=additions,
        deletions=deletions,
        raw_patch=patch,
    )

    if not patch:
        return diff

    # Parse hunks
    hunk_pattern = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)
    hunk_positions = [(m.start(), m) for m in hunk_pattern.finditer(patch)]

    for i, (pos, match) in enumerate(hunk_positions):
        old_start = int(match.group(1))
        old_count = int(match.group(2) or 1)
        new_start = int(match.group(3))
        new_count = int(match.group(4) or 1)

        hunk = DiffHunk(
            old_start=old_start,
            old_count=old_count,
            new_start=new_start,
            new_count=new_count,
        )

        # Get lines until next hunk or end
        end_pos = hunk_positions[i + 1][0] if i + 1 < len(hunk_positions) else len(patch)
        hunk_text = patch[pos:end_pos]
        lines = hunk_text.split("\n")[1:]  # Skip the @@ line

        old_line = old_start
        new_line = new_start

        for line in lines:
            if not line:
                continue

            if line.startswith("+"):
                hunk.lines.append({
                    "type": "add",
                    "content": line[1:],
                    "new_line": new_line,
                    "old_line": None,
                })
                new_line += 1
            elif line.startswith("-"):
                hunk.lines.append({
                    "type": "remove",
                    "content": line[1:],
                    "new_line": None,
                    "old_line": old_line,
                })
                old_line += 1
            elif line.startswith(" "):
                hunk.lines.append({
                    "type": "context",
                    "content": line[1:],
                    "new_line": new_line,
                    "old_line": old_line,
                })
                old_line += 1
                new_line += 1
            elif line.startswith("\\"):
                # "\ No newline at end of file"
                continue

        diff.hunks.append(hunk)

    logger.info(
        f"Parsed diff for '{filename}': {len(diff.hunks)} hunks, "
        f"+{additions}/-{deletions} lines"
    )
    return diff


def parse_pr_diffs(raw_diffs: list[dict]) -> list[FileDiff]:
    """
    Parse all PR file diffs into structured FileDiff objects.

    Args:
        raw_diffs: List of dicts from github_client.get_pr_diff().

    Returns:
        List of parsed FileDiff objects.
    """
    file_diffs = []
    for raw in raw_diffs:
        diff = parse_patch(
            filename=raw["filename"],
            patch=raw.get("patch", ""),
            status=raw.get("status", "modified"),
            additions=raw.get("additions", 0),
            deletions=raw.get("deletions", 0),
        )
        file_diffs.append(diff)

    return file_diffs
