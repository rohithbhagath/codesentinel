"""
Unit Tests for LangGraph Specialist Agents

Tests:
  - Python AST analyzer rules in isolation
  - BaseSpecialistAgent execution flow (mocking LLM calls)
  - All 7 individual specialist agents
  - LangGraph node wrapper adaptation (execution bypass/inclusion checks)
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, MagicMock
import pytest

# Adjust path to find app module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agents.pr_ingestor.models import (
    PRContext, FileChange, FileStatus, DiffHunk, DiffLine, LineType, Provider
)
from app.agents.review_planner.models import ReviewPlan, ReviewDepth, ReviewAgent, TokenEstimate, ComplexityScore
from app.agents.specialist.models import AgentFinding, AgentResult, Severity
from app.agents.specialist.ast_analyzer import analyze_file
from app.agents.specialist import (
    BugDetectorAgent, SecurityAuditAgent, PerformanceAgent, CodeQualityAgent,
    TestCoverageAgent, ArchitectureAgent, DocumentationAgent
)
from app.agents.specialist.base_agent import LLMFindingsList


# ── Fixtures & Helpers ───────────────────────────────────────────────────────

def _make_hunk(file: str, added_lines_content: list[str], start_line: int = 1) -> DiffHunk:
    added = []
    all_lines = []
    for i, content in enumerate(added_lines_content):
        line_no = start_line + i
        line = DiffLine(line_type=LineType.ADDED, content=content, new_line_no=line_no)
        added.append(line)
        all_lines.append(line)
    return DiffHunk(
        file=file,
        hunk_header=f"@@ -0,0 +{start_line},{len(added_lines_content)} @@",
        old_start=0, old_count=0, new_start=start_line, new_count=len(added_lines_content),
        added_lines=added,
        removed_lines=[],
        context_lines=[],
        all_lines=all_lines,
        language="python",
        raw_diff="\n".join(f"+{l.content}" for l in added),
    )


def _make_python_file(filename: str, code: str, status: FileStatus = FileStatus.ADDED) -> FileChange:
    lines = code.splitlines()
    hunk = _make_hunk(filename, lines)
    return FileChange(
        filename=filename,
        status=status,
        additions=len(lines),
        deletions=0,
        hunks=[hunk],
        language="python",
        patch=code,
    )


def _make_pr(files: list[FileChange], title: str = "Test PR") -> PRContext:
    return PRContext(
        provider=Provider.GITHUB,
        repo_full_name="test/repo",
        number=1,
        title=title,
        description="Testing agents",
        state="open",
        source_branch="feature",
        target_branch="main",
        head_sha="sha123",
        changed_files=files,
        total_additions=sum(f.additions for f in files),
        total_deletions=sum(f.deletions for f in files),
        total_changed_files=len(files),
    )


def _make_review_plan(selected_agents: list[ReviewAgent]) -> ReviewPlan:
    return ReviewPlan(
        repo_full_name="test/repo",
        pr_number=1,
        head_sha="sha123",
        provider="github",
        depth=ReviewDepth.STANDARD,
        complexity=ComplexityScore(score=3, rationale="Standard PR", total_files_changed=1),
        selected_agents=selected_agents,
        token_estimate=TokenEstimate(
            diff_tokens=100, context_tokens=100, prompt_tokens=100,
            total_estimate=300, fits_32k=True, fits_128k=True,
            recommended_model="claude-3-5-sonnet", chunking_required=False
        ),
    )


# ── AST Analyzer Tests ───────────────────────────────────────────────────────

class TestASTAnalyzer:

    def test_bare_except_rule(self):
        code = (
            "try:\n"
            "    x = 1 / 0\n"
            "except:\n"
            "    pass\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        bare_except_findings = [f for f in findings if f.rule_id == "BUG-BARE-EXCEPT"]
        assert len(bare_except_findings) == 1
        assert bare_except_findings[0].line_number == 3
        assert bare_except_findings[0].category == "bug"

    def test_base_exception_rule(self):
        code = (
            "try:\n"
            "    x = 1 / 0\n"
            "except BaseException:\n"
            "    pass\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        base_except_findings = [f for f in findings if f.rule_id == "BUG-BASE-EXCEPTION"]
        assert len(base_except_findings) == 1
        assert base_except_findings[0].line_number == 3

    def test_mutable_default_argument(self):
        code = (
            "def test_func(a, b=[]):\n"
            "    return a\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        mutable_findings = [f for f in findings if f.rule_id == "BUG-MUTABLE-DEFAULT"]
        assert len(mutable_findings) == 1
        assert mutable_findings[0].line_number == 1
        assert mutable_findings[0].severity == Severity.ERROR

    def test_cognitive_complexity_rule(self):
        code = (
            "def complex_func(x):\n"
            "    if x > 1:\n"
            "        if x > 2:\n"
            "            for i in range(x):\n"
            "                if i == 5 and x != 10 or x == 20:\n"
            "                    if x < 100:\n"
            "                        while x > 50:\n"
            "                            if x == 75:\n"
            "                                print(x)\n"
            "                            elif x == 80:\n"
            "                                print(x)\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        complex_findings = [f for f in findings if f.rule_id == "QUAL-HIGH-COMPLEXITY"]
        assert len(complex_findings) == 1
        assert "complexity" in complex_findings[0].message

    def test_too_many_arguments(self):
        code = "def large_func(a, b, c, d, e, f):\n    pass\n"
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        args_findings = [f for f in findings if f.rule_id == "QUAL-TOO-MANY-ARGS"]
        assert len(args_findings) == 1

    def test_eval_exec_security_rule(self):
        code = (
            "eval('x + 1')\n"
            "exec('import os')\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        eval_findings = [f for f in findings if f.rule_id == "SEC-INSECURE-EVAL-EXEC"]
        assert len(eval_findings) == 2
        assert all(f.severity == Severity.CRITICAL for f in eval_findings)

    def test_hardcoded_secrets_rule(self):
        code = "AWS_SECRET_ACCESS_KEY = 'AKIAIOSFODNN7INVALID'\n"
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        secret_findings = [f for f in findings if f.rule_id == "SEC-HARDCODED-SECRET"]
        assert len(secret_findings) == 1

    def test_blocking_sleep_in_async_perf_rule(self):
        code = (
            "async def my_async_func():\n"
            "    import time\n"
            "    time.sleep(5)\n"
        )
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        
        sleep_findings = [f for f in findings if f.rule_id == "PERF-SYNC-SLEEP-IN-ASYNC"]
        assert len(sleep_findings) == 1
        assert sleep_findings[0].severity == Severity.ERROR

    def test_assert_in_production(self):
        code = "assert True\n"
        file_change = _make_python_file("app.py", code)
        # Not a test file name
        findings = analyze_file(file_change)
        assert any(f.rule_id == "QUAL-ASSERT-PROD" for f in findings)

        # Test file name should be bypassed
        test_file_change = _make_python_file("test_app.py", code)
        test_findings = analyze_file(test_file_change)
        assert not any(f.rule_id == "QUAL-ASSERT-PROD" for f in test_findings)

    def test_missing_docstring(self):
        code = "def undocumented_func():\n    pass\n"
        file_change = _make_python_file("app.py", code)
        findings = analyze_file(file_change)
        assert any(f.rule_id == "DOC-MISSING-DOCSTRING" for f in findings)


# ── Specialist Agent Integration Tests ───────────────────────────────────────

@pytest.mark.asyncio
class TestSpecialistAgents:

    @pytest.fixture
    def mock_llm_runnable(self):
        runnable = AsyncMock()
        
        # Setup mock structured output
        findings = [
            AgentFinding(
                file_path="app.py",
                line_number=2,
                severity=Severity.WARNING,
                category="bug",
                message="LLM flagged logic concern",
                code_snippet="x = y",
                suggestion="Double check this logic",
                rule_id="BUG-001",
                confidence=0.8
            )
        ]
        runnable.ainvoke.return_value = LLMFindingsList(
            findings=findings,
            summary="LLM review completed successfully."
        )
        return runnable

    @pytest.fixture
    def mock_chat_anthropic(self, mock_llm_runnable):
        chat = MagicMock()
        chat.with_structured_output.return_value = mock_llm_runnable
        return chat

    async def test_bug_detector_agent(self, mock_chat_anthropic):
        # We also trigger a bare except in AST to check merge logic
        code = (
            "def foo():\n"
            "    try:\n"
            "        x = 1\n"
            "    except:\n"
            "        pass\n"
        )
        pr = _make_pr([_make_python_file("app.py", code)])
        agent = BugDetectorAgent(llm=mock_chat_anthropic)
        
        result = await agent.analyze(pr)
        assert result.agent_name == "BugDetectorAgent"
        assert len(result.findings) >= 2  # AST bare except + LLM bug
        
        # Verify findings tags
        rule_ids = [f.rule_id for f in result.findings]
        assert any("AST-BUG-BARE-EXCEPT" in rid for rid in rule_ids)
        assert any("LLM-BUG-001" in rid for rid in rule_ids)

    async def test_security_audit_agent(self, mock_chat_anthropic, mock_llm_runnable):
        # Modify the mock to return security findings
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app.py",
                    line_number=1,
                    severity=Severity.CRITICAL,
                    category="security",
                    message="SQL injection flaw",
                    code_snippet="query = f'SELECT * FROM users WHERE id = {id}'",
                    suggestion="Use parameterized queries",
                    rule_id="SEC-SQLI",
                    confidence=0.95
                )
            ],
            summary="Security analysis complete."
        )
        
        pr = _make_pr([_make_python_file("app.py", "AWS_SECRET = 'SECRET_VAL'\n")])
        agent = SecurityAuditAgent(llm=mock_chat_anthropic)
        
        result = await agent.analyze(pr)
        assert result.agent_name == "SecurityAuditAgent"
        assert len(result.findings) >= 2  # AST hardcoded secret + LLM SQL injection
        
        rule_ids = [f.rule_id for f in result.findings]
        assert any("AST-SEC-HARDCODED-SECRET" in rid for rid in rule_ids)
        assert any("LLM-SEC-SQLI" in rid for rid in rule_ids)

    async def test_performance_agent(self, mock_chat_anthropic, mock_llm_runnable):
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app.py",
                    line_number=4,
                    severity=Severity.WARNING,
                    category="performance",
                    message="N+1 query detection",
                    code_snippet="for u in users: query(u.id)",
                    suggestion="Eager load relationships",
                    rule_id="PERF-NPLUSONE",
                    confidence=0.9
                )
            ],
            summary="Performance optimization reviews."
        )
        
        # Try-sleep inside async AST
        code = (
            "async def my_sleep():\n"
            "    time.sleep(1)\n"
        )
        pr = _make_pr([_make_python_file("app.py", code)])
        agent = PerformanceAgent(llm=mock_chat_anthropic)
        
        result = await agent.analyze(pr)
        assert result.agent_name == "PerformanceAgent"
        assert len(result.findings) >= 2
        
        rule_ids = [f.rule_id for f in result.findings]
        assert any("AST-PERF-SYNC-SLEEP-IN-ASYNC" in rid for rid in rule_ids)
        assert any("LLM-PERF-NPLUSONE" in rid for rid in rule_ids)

    async def test_code_quality_agent(self, mock_chat_anthropic, mock_llm_runnable):
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app.py",
                    line_number=2,
                    severity=Severity.INFO,
                    category="quality",
                    message="Naming scheme conflict",
                    code_snippet="badName = 1",
                    suggestion="Use snake_case for Python variables",
                    rule_id="QUAL-NAMING",
                    confidence=0.85
                )
            ],
            summary="Code quality reviews."
        )
        
        # Test function with too many arguments
        code = "def complex(a, b, c, d, e, f):\n    assert True\n"
        pr = _make_pr([_make_python_file("app.py", code)])
        agent = CodeQualityAgent(llm=mock_chat_anthropic)
        
        result = await agent.analyze(pr)
        assert result.agent_name == "CodeQualityAgent"
        assert len(result.findings) >= 3  # AST too many args + AST assert in production + LLM naming
        
        rule_ids = [f.rule_id for f in result.findings]
        assert any("AST-QUAL-TOO-MANY-ARGS" in rid for rid in rule_ids)
        assert any("AST-QUAL-ASSERT-PROD" in rid for rid in rule_ids)
        assert any("LLM-QUAL-NAMING" in rid for rid in rule_ids)

    async def test_test_coverage_agent(self, mock_chat_anthropic, mock_llm_runnable):
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app/math.py",
                    line_number=1,
                    severity=Severity.WARNING,
                    category="test_coverage",
                    message="No test coverage detected for new functions",
                    code_snippet="def add(a, b): return a + b",
                    suggestion="Add a test case in tests/test_math.py",
                    rule_id="TEST-MISSING-COVERAGE",
                    confidence=0.9
                )
            ],
            summary="Test coverage analysis complete."
        )
        
        pr = _make_pr([_make_python_file("app/math.py", "def add(a,b): return a+b")])
        agent = TestCoverageAgent(llm=mock_chat_anthropic)
        result = await agent.analyze(pr)
        assert result.agent_name == "TestCoverageAgent"
        assert len(result.findings) == 1

    async def test_architecture_agent(self, mock_chat_anthropic, mock_llm_runnable):
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app/controllers/user.py",
                    line_number=1,
                    severity=Severity.ERROR,
                    category="architecture",
                    message="Direct database connection in controller layer",
                    code_snippet="from app.db import session",
                    suggestion="Inject service or repository class instead",
                    rule_id="ARCH-LAYERING",
                    confidence=0.9
                )
            ],
            summary="Architecture check complete."
        )
        
        pr = _make_pr([_make_python_file("app/controllers/user.py", "from app.db import session")])
        agent = ArchitectureAgent(llm=mock_chat_anthropic)
        result = await agent.analyze(pr)
        assert result.agent_name == "ArchitectureAgent"
        assert len(result.findings) == 1

    async def test_documentation_agent(self, mock_chat_anthropic, mock_llm_runnable):
        mock_llm_runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app/services.py",
                    line_number=5,
                    severity=Severity.INFO,
                    category="documentation",
                    message="Docstring does not describe all parameters",
                    code_snippet="def query(user_id):",
                    suggestion="Add user_id description to docstring",
                    rule_id="DOC-PARAMS",
                    confidence=0.8
                )
            ],
            summary="Documentation check complete."
        )
        
        pr = _make_pr([_make_python_file("app/services.py", "def query(user_id):\n    pass\n")])
        agent = DocumentationAgent(llm=mock_chat_anthropic)
        result = await agent.analyze(pr)
        assert result.agent_name == "DocumentationAgent"
        # 1 AST missing docstring + 1 LLM param mismatch
        assert len(result.findings) == 2


# ── LangGraph Node Execution Tests ───────────────────────────────────────────

@pytest.mark.asyncio
class TestLangGraphNodeIntegration:

    @pytest.fixture
    def mock_chat(self):
        runnable = AsyncMock()
        runnable.ainvoke.return_value = LLMFindingsList(
            findings=[
                AgentFinding(
                    file_path="app.py",
                    line_number=1,
                    severity=Severity.INFO,
                    category="bug",
                    message="Node execution finding",
                    confidence=0.8
                )
            ],
            summary="Node check ran."
        )
        chat = MagicMock()
        chat.with_structured_output.return_value = runnable
        return chat

    async def test_node_execution_when_selected(self, mock_chat):
        # selected security and logic
        plan = _make_review_plan([ReviewAgent.SECURITY, ReviewAgent.LOGIC])
        pr = _make_pr([_make_python_file("app.py", "def foo(): pass")])
        
        state = {
            "pr_context": pr,
            "review_plan": plan,
            "specialist_findings": [],
            "specialist_results": []
        }
        
        # Test BugDetectorAgent (logic_agent) - should run
        node_fn = BugDetectorAgent(llm=mock_chat).as_node()
        new_state = await node_fn(state)
        
        assert "bugdetectoragent_result" in new_state
        assert len(new_state["specialist_findings"]) >= 1
        assert len(new_state["specialist_results"]) == 1

    async def test_node_execution_bypassed_when_not_selected(self, mock_chat):
        # selected ONLY security_agent
        plan = _make_review_plan([ReviewAgent.SECURITY])
        pr = _make_pr([_make_python_file("app.py", "def foo(): pass")])
        
        state = {
            "pr_context": pr,
            "review_plan": plan,
            "specialist_findings": [],
            "specialist_results": []
        }
        
        # Test BugDetectorAgent (logic_agent) - should bypass
        node_fn = BugDetectorAgent(llm=mock_chat).as_node()
        new_state = await node_fn(state)
        
        # State must remain exactly unchanged for the findings keys
        assert "bugdetectoragent_result" not in new_state
        assert len(new_state["specialist_findings"]) == 0
        assert len(new_state["specialist_results"]) == 0

    async def test_node_execution_runs_without_plan_fallback(self, mock_chat):
        # No plan in state at all
        pr = _make_pr([_make_python_file("app.py", "def foo(): pass")])
        
        state = {
            "pr_context": pr,
            "specialist_findings": [],
            "specialist_results": []
        }
        
        # Should run anyway
        node_fn = BugDetectorAgent(llm=mock_chat).as_node()
        new_state = await node_fn(state)
        
        assert "bugdetectoragent_result" in new_state
        assert len(new_state["specialist_findings"]) >= 1
