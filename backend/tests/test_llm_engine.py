import pytest
from unittest.mock import AsyncMock, MagicMock

from app.llm.formatter import (
    format_severity_badge,
    format_fix_suggestion,
    format_comment_body,
    enforce_approval_logic,
)
from app.llm.prompts import build_user_prompt
from app.llm.client import (
    ClaudeReviewEngine,
    LLMReviewOutput,
    LLMFinding,
    LLMInlineComment,
)
from app.agents.pr_ingestor.models import PRContext, Provider, FileChange, FileStatus, CommitInfo, CommentInfo


# ---------------------------------------------------------------------------
# Formatter Tests
# ---------------------------------------------------------------------------

def test_format_severity_badge():
    assert format_severity_badge("critical") == "🔴 **CRITICAL**"
    assert format_severity_badge("warning") == "⚠️ **WARNING**"
    assert format_severity_badge("info") == "ℹ️ **INFO**"
    assert format_severity_badge("unknown") == "🔹 **UNKNOWN**"


def test_format_fix_suggestion():
    assert format_fix_suggestion("") == ""
    assert format_fix_suggestion(None) == ""
    
    # Needs wrapping
    assert format_fix_suggestion("def hello():\n    pass") == "\n\n```suggestion\ndef hello():\n    pass\n```"
    
    # Already wrapped
    already_wrapped = "```suggestion\ndef hello():\n    pass\n```"
    assert format_fix_suggestion(already_wrapped) == "\n\n" + already_wrapped


def test_format_comment_body():
    body = format_comment_body("warning", "Avoid long methods.", "def method():\n  pass")
    assert "⚠️ **WARNING**" in body
    assert "Avoid long methods." in body
    assert "```suggestion" in body
    assert "def method():" in body


def test_enforce_approval_logic():
    # Empty findings -> approved
    assert enforce_approval_logic([]) == "approved"
    
    # Critical finding present -> request_changes
    assert enforce_approval_logic([
        {"severity": "critical", "message": "SQL Injection"},
        {"severity": "warning", "message": "Naming issue"}
    ]) == "request_changes"
    
    # Warning finding present (no critical) -> comment
    assert enforce_approval_logic([
        {"severity": "warning", "message": "Naming issue"},
        {"severity": "info", "message": "Typo"}
    ]) == "comment"
    
    # Only info findings -> approved
    assert enforce_approval_logic([
        {"severity": "info", "message": "Typo"},
        {"severity": "INFO", "message": "Clean code"}
    ]) == "approved"


# ---------------------------------------------------------------------------
# Prompt Builder Tests
# ---------------------------------------------------------------------------

def test_build_user_prompt():
    file_change = FileChange(
        filename="main.py",
        status=FileStatus.MODIFIED,
        additions=5,
        deletions=2,
        patch="@@ -1,3 +1,6 @@\n-old line\n+new line"
    )
    commit = CommitInfo(
        sha="abcdef123456",
        message="feat: cool feature",
        author_username="dev_user"
    )
    comment = CommentInfo(
        id="c1",
        body="Nit here",
        author="reviewer",
        file_path="main.py",
        line=2,
        is_inline=True
    )
    
    prompt = build_user_prompt(
        title="Refactor core helper",
        description="This fixes code quality issues.",
        author="coder",
        changed_files=[file_change],
        commits=[commit],
        existing_comments=[comment]
    )
    
    assert "Refactor core helper" in prompt
    assert "This fixes code quality issues." in prompt
    assert "abcdef12" in prompt
    assert "feat: cool feature" in prompt
    assert "main.py" in prompt
    assert "Nit here" in prompt


# ---------------------------------------------------------------------------
# Client Review Engine Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_claude_review_engine():
    # 1. Setup mock response structure
    mock_output = LLMReviewOutput(
        findings=[
            LLMFinding(
                file_path="app.py",
                line_number=10,
                severity="warning",
                category="bug",
                message="Division by zero potential.",
                suggestion="Check if denominator is zero.",
                rule_id="BUG-001"
            )
        ],
        pr_summary="Detailed summary of pull request changes.",
        verdict="comment",
        inline_comments=[
            LLMInlineComment(
                file_path="app.py",
                line_number=10,
                severity="warning",
                message="Division by zero potential.",
                suggestion="Check if denominator is zero."
            )
        ]
    )
    
    # 2. Instantiate and mock the LLM invocation
    engine = ClaudeReviewEngine(api_key="test_key")
    engine.structured_llm = AsyncMock()
    engine.structured_llm.ainvoke.return_value = mock_output
    
    # 3. Assemble PRContext input
    file_change = FileChange(
        filename="app.py",
        status=FileStatus.MODIFIED,
        additions=10,
        deletions=0,
        patch="@@ -10,1 +10,2 @@\n+x = y / z"
    )
    pr_context = PRContext(
        provider=Provider.GITHUB,
        repo_full_name="org/repo",
        number=42,
        title="Fix calculation",
        description="Allows dynamic calculations",
        state="open",
        source_branch="feat/calc",
        target_branch="main",
        head_sha="sha123",
        changed_files=[file_change]
    )
    
    # 4. Invoke review
    result = await engine.review_pull_request(pr_context)
    
    # 5. Assertions
    assert result["verdict"] == "comment"
    assert result["pr_summary"] == "Detailed summary of pull request changes."
    
    assert len(result["findings"]) == 1
    assert result["findings"][0]["file_path"] == "app.py"
    assert result["findings"][0]["severity"] == "warning"
    
    assert len(result["inline_comments"]) == 1
    assert result["inline_comments"][0]["file_path"] == "app.py"
    assert result["inline_comments"][0]["line_number"] == 10
    
    # Assert comment body has formatting decorations applied
    body = result["inline_comments"][0]["body"]
    assert "⚠️ **WARNING**" in body
    assert "Division by zero potential." in body
    assert "```suggestion" in body
    
    # Ensure system prompt was used
    engine.structured_llm.ainvoke.assert_called_once()
