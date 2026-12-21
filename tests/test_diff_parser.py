"""Unit tests for the unified-diff parser.

These import only ``backend.services.diff_parser`` (standard library only),
so they run without API keys, network access, or the Gemini/GitHub SDKs.
"""

from backend.services.diff_parser import (
    detect_language,
    parse_patch,
    parse_pr_diffs,
)

SAMPLE_PATCH = """@@ -1,3 +1,4 @@
 import os
-x = 1
+x = 2
+y = 3
 print(x)"""


def test_detect_language_known_extensions():
    assert detect_language("app/main.py") == "python"
    assert detect_language("src/index.tsx") == "tsx"
    assert detect_language("deploy.yaml") == "yaml"
    assert detect_language("README.md") == "markdown"


def test_detect_language_unknown_extension():
    assert detect_language("archive.tar.gz") == "unknown"
    assert detect_language("LICENSE") == "unknown"


def test_parse_patch_tracks_line_numbers():
    diff = parse_patch("main.py", SAMPLE_PATCH, additions=2, deletions=1)

    assert diff.filename == "main.py"
    assert diff.language == "python"
    assert diff.status == "modified"
    assert len(diff.hunks) == 1

    lines = diff.hunks[0].lines
    assert [line["type"] for line in lines] == [
        "context",
        "remove",
        "add",
        "add",
        "context",
    ]
    # Added lines get new-file numbers; the removed line keeps its old number.
    assert lines[1]["old_line"] == 2
    assert lines[1]["new_line"] is None
    assert lines[2]["new_line"] == 2
    assert lines[3]["new_line"] == 3
    assert lines[4]["new_line"] == 4


def test_changed_lines_text_only_lists_additions():
    diff = parse_patch("main.py", SAMPLE_PATCH, additions=2, deletions=1)
    assert diff.changed_lines_text == "L2: x = 2\nL3: y = 3"


def test_context_with_changes_includes_prefixes():
    diff = parse_patch("main.py", SAMPLE_PATCH, additions=2, deletions=1)
    rendered = diff.context_with_changes
    assert "+    2 | x = 2" in rendered
    assert "-    2 | x = 1" in rendered


def test_parse_patch_empty_patch_has_no_hunks():
    diff = parse_patch("image.png", "", status="added")
    assert diff.hunks == []
    assert diff.changed_lines_text == ""


def test_parse_patch_multiple_hunks():
    patch = "@@ -1 +1 @@\n-a\n+b\n@@ -10,2 +10,2 @@\n keep\n-c\n+d"
    diff = parse_patch("mod.py", patch, additions=2, deletions=2)
    assert len(diff.hunks) == 2
    assert diff.hunks[1].new_start == 10
    assert diff.changed_lines_text == "L1: b\nL11: d"


def test_parse_pr_diffs_maps_raw_dicts():
    raw = [
        {
            "filename": "a.py",
            "status": "added",
            "patch": "@@ -0,0 +1 @@\n+print('hi')",
            "additions": 1,
            "deletions": 0,
        },
        {"filename": "b.unknown", "patch": "", "additions": 0, "deletions": 0},
    ]
    diffs = parse_pr_diffs(raw)
    assert [d.filename for d in diffs] == ["a.py", "b.unknown"]
    assert diffs[0].status == "added"
    assert diffs[0].changed_lines_text == "L1: print('hi')"
    # Missing keys fall back to defaults instead of raising.
    assert diffs[1].status == "modified"
    assert diffs[1].language == "unknown"
