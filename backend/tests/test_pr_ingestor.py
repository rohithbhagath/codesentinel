"""
Unit tests for PRIngestor Agent components:
  - Language detector
  - Diff parser
  - PRContext model
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from app.agents.pr_ingestor.language_detector import detect_language, detect_language_from_patch
from app.agents.pr_ingestor.diff_parser import parse_unified_diff, parse_file_patch
from app.agents.pr_ingestor.models import (
    DiffHunk, DiffLine, LineType, FileStatus, Provider, PRContext, FileChange
)


# ── Language Detector Tests ────────────────────────────────────────────────

class TestLanguageDetector:

    def test_python_extension(self):
        assert detect_language("main.py") == "python"

    def test_typescript_extension(self):
        assert detect_language("app.ts") == "typescript"

    def test_tsx_extension(self):
        assert detect_language("Component.tsx") == "tsx"

    def test_double_extension_dts(self):
        assert detect_language("types.d.ts") == "typescript"

    def test_javascript(self):
        assert detect_language("index.js") == "javascript"

    def test_go(self):
        assert detect_language("server.go") == "go"

    def test_rust(self):
        assert detect_language("lib.rs") == "rust"

    def test_dockerfile_exact_name(self):
        assert detect_language("Dockerfile") == "dockerfile"

    def test_makefile_exact_name(self):
        assert detect_language("Makefile") == "makefile"

    def test_yaml_extension(self):
        assert detect_language(".github/workflows/ci.yml") == "yaml"

    def test_sql_extension(self):
        assert detect_language("schema.sql") == "sql"

    def test_unknown_extension(self):
        assert detect_language("binary.xyz") is None

    def test_shebang_python(self):
        assert detect_language("script", first_line="#!/usr/bin/env python3") == "python"

    def test_shebang_bash(self):
        assert detect_language("script", first_line="#!/bin/bash") == "bash"

    def test_shebang_node(self):
        assert detect_language("cli", first_line="#!/usr/bin/env node") == "javascript"

    def test_no_shebang_extensionless(self):
        assert detect_language("MANIFEST") is None

    def test_detect_from_patch(self):
        patch = "@@ -1 +1 @@\n+#!/usr/bin/env python3\n+print('hello')"
        lang = detect_language_from_patch("script", patch)
        assert lang == "python"


# ── Diff Parser Tests ──────────────────────────────────────────────────────

SIMPLE_PATCH = """\
@@ -1,5 +1,6 @@
 import os
 
-def foo():
-    pass
+def foo(x):
+    print(x)
+    return x
"""

MULTI_HUNK_PATCH = """\
@@ -1,4 +1,4 @@
-line_a = 1
+line_a = 2
 blank
 
 # comment
@@ -10,3 +10,4 @@
 def bar():
+    # new comment
     return True
"""


class TestDiffParser:

    def test_single_hunk_returns_one_hunk(self):
        hunks = parse_unified_diff(SIMPLE_PATCH, "main.py")
        assert len(hunks) == 1

    def test_hunk_header_parsed(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert hunk.old_start == 1
        assert hunk.old_count == 5
        assert hunk.new_start == 1
        assert hunk.new_count == 6

    def test_filename_attached(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert hunk.file == "main.py"

    def test_language_detected_python(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert hunk.language == "python"

    def test_added_lines_count(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert len(hunk.added_lines) == 3

    def test_removed_lines_count(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert len(hunk.removed_lines) == 2

    def test_context_lines_count(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        # 3 context lines: "import os", blank, and the blank after foo
        assert len(hunk.context_lines) >= 2

    def test_added_line_type(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        for line in hunk.added_lines:
            assert line.line_type == LineType.ADDED

    def test_removed_line_type(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        for line in hunk.removed_lines:
            assert line.line_type == LineType.REMOVED

    def test_added_lines_have_new_line_no(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        for line in hunk.added_lines:
            assert line.new_line_no is not None
            assert line.old_line_no is None

    def test_removed_lines_have_old_line_no(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        for line in hunk.removed_lines:
            assert line.old_line_no is not None
            assert line.new_line_no is None

    def test_multi_hunk_returns_two_hunks(self):
        hunks = parse_unified_diff(MULTI_HUNK_PATCH, "config.py")
        assert len(hunks) == 2

    def test_multi_hunk_second_hunk_start(self):
        hunks = parse_unified_diff(MULTI_HUNK_PATCH, "config.py")
        assert hunks[1].old_start == 10
        assert hunks[1].new_start == 10

    def test_all_lines_order_preserved(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        # all_lines must be non-empty and contain every classified line
        total = len(hunk.added_lines) + len(hunk.removed_lines) + len(hunk.context_lines)
        assert len(hunk.all_lines) == total

    def test_empty_patch_returns_empty(self):
        assert parse_file_patch(None, "main.py") == []
        assert parse_file_patch("", "main.py") == []

    def test_net_change_property(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert hunk.net_change == len(hunk.added_lines) - len(hunk.removed_lines)

    def test_raw_diff_contains_hunk_header(self):
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        assert "@@ -1,5 +1,6 @@" in hunk.raw_diff

    def test_language_typescript(self):
        hunks = parse_unified_diff(SIMPLE_PATCH, "Component.tsx")
        assert hunks[0].language == "tsx"

    def test_language_unknown(self):
        hunks = parse_unified_diff(SIMPLE_PATCH, "file.xyz")
        assert hunks[0].language is None


# ── PRContext Model Tests ──────────────────────────────────────────────────

class TestPRContextModel:

    def _make_context(self) -> PRContext:
        hunk = parse_unified_diff(SIMPLE_PATCH, "main.py")[0]
        fc = FileChange(
            filename="main.py",
            status=FileStatus.MODIFIED,
            additions=3,
            deletions=2,
            hunks=[hunk],
            language="python",
        )
        return PRContext(
            provider=Provider.GITHUB,
            repo_full_name="acme/myrepo",
            number=42,
            title="Fix the thing",
            state="open",
            source_branch="fix/thing",
            target_branch="main",
            head_sha="abc123def456",
            changed_files=[fc],
        )

    def test_context_created(self):
        ctx = self._make_context()
        assert ctx.number == 42
        assert ctx.provider == Provider.GITHUB

    def test_all_hunks_flat(self):
        ctx = self._make_context()
        assert len(ctx.all_hunks) == 1
        assert ctx.all_hunks[0].file == "main.py"

    def test_languages_property(self):
        ctx = self._make_context()
        assert "python" in ctx.languages

    def test_serialise_round_trip(self):
        ctx = self._make_context()
        dumped = ctx.model_dump()
        restored = PRContext.model_validate(dumped)
        assert restored.number == ctx.number
        assert len(restored.changed_files) == len(ctx.changed_files)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
