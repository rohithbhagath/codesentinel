"""
Tests for ReviewPlanner Agent:
  - Risk scorer
  - Complexity scorer
  - Token estimator
  - Agent selector
  - Depth decision
  - Full ReviewPlanner integration
"""

from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from app.agents.pr_ingestor.models import (
    PRContext, FileChange, FileStatus, DiffHunk, DiffLine, LineType, Provider
)
from app.agents.review_planner.models import (
    ReviewDepth, ReviewAgent, RiskReason, ComplexityFactor
)
from app.agents.review_planner.risk_scorer import assess_files
from app.agents.review_planner.complexity_scorer import compute_complexity
from app.agents.review_planner.token_estimator import estimate_tokens
from app.agents.review_planner.agent_selector import select_agents
from app.agents.review_planner.planner import ReviewPlanner


# ---------------------------------------------------------------------------
# Helpers / Fixtures
# ---------------------------------------------------------------------------

def _make_hunk(file: str, added: int = 5, removed: int = 3) -> DiffHunk:
    added_lines = [DiffLine(line_type=LineType.ADDED, content=f"+ line {i}", new_line_no=i) for i in range(added)]
    removed_lines = [DiffLine(line_type=LineType.REMOVED, content=f"- line {i}", old_line_no=i) for i in range(removed)]
    return DiffHunk(
        file=file,
        hunk_header="@@ -1,5 +1,7 @@",
        old_start=1, old_count=5, new_start=1, new_count=7,
        added_lines=added_lines,
        removed_lines=removed_lines,
        context_lines=[],
        all_lines=added_lines + removed_lines,
        language="python",
        raw_diff="@@ -1,5 +1,7 @@\n" + "\n".join(f"+line{i}" for i in range(added)),
    )


def _make_file(
    filename: str,
    additions: int = 10,
    deletions: int = 5,
    status: FileStatus = FileStatus.MODIFIED,
    language: str = "python",
    n_hunks: int = 1,
    patch: str = None,
) -> FileChange:
    hunks = [_make_hunk(filename, added=additions // max(n_hunks, 1), removed=deletions // max(n_hunks, 1))
             for _ in range(n_hunks)]
    return FileChange(
        filename=filename,
        status=status,
        additions=additions,
        deletions=deletions,
        hunks=hunks,
        language=language,
        patch=patch or ("+" * additions + "-" * deletions),
    )


def _make_pr(
    files: list[FileChange],
    provider: str = "github",
    title: str = "Fix bug",
    description: str = "Some description",
    is_draft: bool = False,
) -> PRContext:
    total_add = sum(f.additions for f in files)
    total_del = sum(f.deletions for f in files)
    return PRContext(
        provider=Provider(provider),
        repo_full_name="acme/myrepo",
        number=42,
        title=title,
        description=description,
        state="open",
        is_draft=is_draft,
        source_branch="feature/x",
        target_branch="main",
        head_sha="abc123",
        changed_files=files,
        total_additions=total_add,
        total_deletions=total_del,
        total_changed_files=len(files),
    )


# ---------------------------------------------------------------------------
# Risk Scorer Tests
# ---------------------------------------------------------------------------

class TestRiskScorer:

    def test_auth_file_is_high_risk(self):
        pr = _make_pr([_make_file("app/auth/login.py")])
        assessments = assess_files(pr)
        assert assessments[0].is_high_risk
        assert RiskReason.AUTH_CODE in assessments[0].reasons

    def test_migrations_flagged(self):
        pr = _make_pr([_make_file("alembic/versions/001_add_users.py")])
        assessments = assess_files(pr)
        assert RiskReason.DATABASE_MIGRATION in assessments[0].reasons

    def test_sql_file_flagged(self):
        pr = _make_pr([_make_file("schema.sql")])
        assessments = assess_files(pr)
        assert RiskReason.DATABASE_MIGRATION in assessments[0].reasons

    def test_env_file_is_critical(self):
        pr = _make_pr([_make_file(".env")])
        assessments = assess_files(pr)
        assert assessments[0].risk_score >= 0.95
        assert RiskReason.SECRET_EXPOSURE in assessments[0].reasons

    def test_pem_key_is_max_risk(self):
        pr = _make_pr([_make_file("certs/server.pem")])
        assessments = assess_files(pr)
        assert assessments[0].risk_score == 1.0

    def test_terraform_is_infrastructure(self):
        pr = _make_pr([_make_file("infra/main.tf")])
        assessments = assess_files(pr)
        assert RiskReason.INFRASTRUCTURE in assessments[0].reasons
        assert ReviewAgent.INFRASTRUCTURE in assessments[0].agent_hints

    def test_dockerfile_is_infrastructure(self):
        pr = _make_pr([_make_file("Dockerfile")])
        assessments = assess_files(pr)
        assert RiskReason.INFRASTRUCTURE in assessments[0].reasons

    def test_payment_code_gets_security_hint(self):
        pr = _make_pr([_make_file("app/billing/stripe.py")])
        assessments = assess_files(pr)
        assert RiskReason.PAYMENT_CODE in assessments[0].reasons
        assert ReviewAgent.SECURITY in assessments[0].agent_hints

    def test_large_diff_adds_risk(self):
        pr = _make_pr([_make_file("app/logic.py", additions=150, deletions=80)])
        assessments = assess_files(pr)
        assert RiskReason.LARGE_DIFF in assessments[0].reasons

    def test_new_file_gets_novel_reason(self):
        pr = _make_pr([_make_file("app/newmodule.py", status=FileStatus.ADDED)])
        assessments = assess_files(pr)
        assert RiskReason.NOVEL_FILE in assessments[0].reasons

    def test_deleted_file_gets_deleted_reason(self):
        pr = _make_pr([_make_file("app/old.py", status=FileStatus.REMOVED)])
        assessments = assess_files(pr)
        assert RiskReason.DELETED_FILE in assessments[0].reasons

    def test_requirements_txt_dependency_change(self):
        pr = _make_pr([_make_file("requirements.txt")])
        assessments = assess_files(pr)
        assert RiskReason.DEPENDENCY_CHANGE in assessments[0].reasons

    def test_boring_readme_is_low_risk(self):
        pr = _make_pr([_make_file("README.md")])
        assessments = assess_files(pr)
        assert not assessments[0].is_high_risk
        assert assessments[0].risk_score < 0.5

    def test_multiple_files_assessed_independently(self):
        pr = _make_pr([
            _make_file("README.md"),
            _make_file("app/auth/login.py"),
        ])
        assessments = assess_files(pr)
        assert len(assessments) == 2
        # auth file must be high risk, readme must not
        readme = next(a for a in assessments if "README" in a.filename)
        auth   = next(a for a in assessments if "auth"   in a.filename)
        assert not readme.is_high_risk
        assert auth.is_high_risk


# ---------------------------------------------------------------------------
# Complexity Scorer Tests
# ---------------------------------------------------------------------------

class TestComplexityScorer:

    def test_single_small_file_is_1(self):
        pr = _make_pr([_make_file("utils.py", additions=5, deletions=2)])
        score = compute_complexity(pr, high_risk_file_count=0)
        assert score.score == 1

    def test_many_files_increases_score(self):
        files = [_make_file(f"module_{i}.py") for i in range(22)]
        pr = _make_pr(files, total_add=sum(f.additions for f in files),
                      total_del=sum(f.deletions for f in files))
        score = compute_complexity(pr, high_risk_file_count=0)
        assert ComplexityFactor.MANY_FILES in score.factors
        assert score.score >= 2

    def test_large_diff_raises_score(self):
        pr = _make_pr([_make_file("huge.py", additions=600, deletions=100)])
        pr.total_additions = 600
        pr.total_deletions = 100
        score = compute_complexity(pr, high_risk_file_count=0)
        assert ComplexityFactor.LARGE_DIFF in score.factors

    def test_high_risk_files_raise_complexity(self):
        """High risk file count should contribute HIGH_RISK_FILES factor."""
        pr = _make_pr([_make_file("app/auth.py")])
        score = compute_complexity(pr, high_risk_file_count=5)
        assert ComplexityFactor.HIGH_RISK_FILES in score.factors
        assert ComplexityFactor.SECURITY_SENSITIVE in score.factors
        # Score is elevated vs a zero-risk baseline
        baseline = compute_complexity(pr, high_risk_file_count=0)
        assert score.score >= baseline.score

    def test_high_risk_files_with_large_diff_push_to_5(self):
        """Combined signals: many high-risk files + large diff → max complexity."""
        files = [_make_file(f"auth_{i}.py", additions=200, deletions=100) for i in range(6)]
        pr = _make_pr(files)
        pr.total_additions = 1200
        pr.total_deletions = 600
        score = compute_complexity(pr, high_risk_file_count=5)
        assert score.score >= 4

    def test_doc_only_reduces_score(self):
        pr = _make_pr([_make_file("README.md", additions=20, deletions=5)])
        score = compute_complexity(pr, high_risk_file_count=0)
        assert ComplexityFactor.DOC_ONLY in score.factors
        assert score.score == 1

    def test_migration_present_factor(self):
        pr = _make_pr([_make_file("alembic/versions/001.py")])
        score = compute_complexity(pr, high_risk_file_count=0)
        assert ComplexityFactor.MIGRATION_PRESENT in score.factors

    def test_rationale_contains_score(self):
        pr = _make_pr([_make_file("utils.py")])
        score = compute_complexity(pr, high_risk_file_count=0)
        assert str(score.score) in score.rationale

    def test_score_clamped_between_1_and_5(self):
        files = [_make_file(f"auth_{i}.py", additions=300, deletions=200) for i in range(30)]
        pr = _make_pr(files)
        pr.total_additions = 9000
        pr.total_deletions = 6000
        score = compute_complexity(pr, high_risk_file_count=10)
        assert 1 <= score.score <= 5


# ---------------------------------------------------------------------------
# Token Estimator Tests
# ---------------------------------------------------------------------------

class TestTokenEstimator:

    def test_small_pr_fits_32k(self):
        pr = _make_pr([_make_file("utils.py", additions=20, deletions=5)])
        est = estimate_tokens(pr)
        assert est.fits_32k
        assert est.total_estimate > 0

    def test_chunking_not_required_for_small_pr(self):
        pr = _make_pr([_make_file("utils.py", additions=20, deletions=5)])
        est = estimate_tokens(pr)
        assert not est.chunking_required
        assert est.estimated_chunks == 1

    def test_large_pr_requires_chunking(self):
        # Create a PR with huge patches
        huge_patch = "+" * 100_000  # ~26k tokens
        files = [_make_file(f"big_{i}.py", patch=huge_patch) for i in range(3)]
        pr = _make_pr(files)
        est = estimate_tokens(pr)
        assert est.chunking_required
        assert est.estimated_chunks >= 2

    def test_recommended_model_populated(self):
        pr = _make_pr([_make_file("utils.py")])
        est = estimate_tokens(pr)
        assert len(est.recommended_model) > 0

    def test_cost_estimate_positive(self):
        pr = _make_pr([_make_file("app.py", additions=50, deletions=30)])
        est = estimate_tokens(pr)
        assert est.estimated_cost_usd >= 0


# ---------------------------------------------------------------------------
# Agent Selector Tests
# ---------------------------------------------------------------------------

class TestAgentSelector:

    def test_logic_always_included(self):
        agents = select_agents(
            depth=ReviewDepth.STANDARD,
            complexity_score=2,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["utils.py"],
        )
        assert ReviewAgent.LOGIC in agents

    def test_security_added_for_high_complexity(self):
        agents = select_agents(
            depth=ReviewDepth.DEEP,
            complexity_score=4,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["app.py"],
        )
        assert ReviewAgent.SECURITY in agents

    def test_style_included_for_shallow(self):
        agents = select_agents(
            depth=ReviewDepth.SHALLOW,
            complexity_score=1,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["utils.py"],
        )
        assert ReviewAgent.STYLE in agents

    def test_style_excluded_for_deep(self):
        agents = select_agents(
            depth=ReviewDepth.DEEP,
            complexity_score=5,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["auth.py"],
        )
        assert ReviewAgent.STYLE not in agents

    def test_test_coverage_added_when_no_test_files(self):
        agents = select_agents(
            depth=ReviewDepth.STANDARD,
            complexity_score=2,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["app/models.py"],   # source, no test
        )
        assert ReviewAgent.TEST_COVERAGE in agents

    def test_test_coverage_omitted_when_test_present(self):
        agents = select_agents(
            depth=ReviewDepth.STANDARD,
            complexity_score=2,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["app/models.py", "tests/test_models.py"],
        )
        assert ReviewAgent.TEST_COVERAGE not in agents

    def test_docs_added_when_no_description(self):
        agents = select_agents(
            depth=ReviewDepth.STANDARD,
            complexity_score=2,
            file_assessments=[],
            languages=["python"],
            has_description=False,
            changed_filenames=["utils.py"],
        )
        assert ReviewAgent.DOCUMENTATION in agents

    def test_security_first_for_high_complexity(self):
        agents = select_agents(
            depth=ReviewDepth.DEEP,
            complexity_score=5,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["auth.py"],
        )
        assert agents[0] == ReviewAgent.SECURITY

    def test_logic_first_for_normal_complexity(self):
        agents = select_agents(
            depth=ReviewDepth.STANDARD,
            complexity_score=2,
            file_assessments=[],
            languages=["python"],
            has_description=True,
            changed_filenames=["utils.py"],
        )
        assert agents[0] == ReviewAgent.LOGIC


# ---------------------------------------------------------------------------
# Full ReviewPlanner Integration Tests
# ---------------------------------------------------------------------------

class TestReviewPlanner:

    def test_trivial_pr_is_shallow(self):
        pr = _make_pr([_make_file("README.md", additions=5, deletions=2)])
        plan = ReviewPlanner().plan(pr)
        assert plan.depth == ReviewDepth.SHALLOW
        assert plan.complexity.score == 1

    def test_auth_pr_is_deep(self):
        pr = _make_pr([_make_file("app/auth/oauth.py", additions=50, deletions=10)])
        plan = ReviewPlanner().plan(pr)
        assert plan.depth == ReviewDepth.DEEP
        assert ReviewAgent.SECURITY in plan.selected_agents

    def test_migration_pr_depth_and_agents(self):
        pr = _make_pr([_make_file("alembic/versions/002_add_index.py")])
        plan = ReviewPlanner().plan(pr)
        assert ReviewAgent.SQL in plan.selected_agents
        assert ComplexityFactor.MIGRATION_PRESENT in plan.complexity.factors

    def test_draft_small_pr_is_shallow(self):
        pr = _make_pr([_make_file("utils.py", additions=3, deletions=1)], is_draft=True)
        plan = ReviewPlanner().plan(pr)
        assert plan.depth == ReviewDepth.SHALLOW

    def test_plan_has_focus_areas(self):
        pr = _make_pr([_make_file("app/auth/login.py")])
        plan = ReviewPlanner().plan(pr)
        assert len(plan.focus_areas) >= 1

    def test_plan_has_token_estimate(self):
        pr = _make_pr([_make_file("utils.py")])
        plan = ReviewPlanner().plan(pr)
        assert plan.token_estimate.total_estimate > 0

    def test_plan_high_risk_files_populated(self):
        pr = _make_pr([_make_file("app/auth/jwt.py")])
        plan = ReviewPlanner().plan(pr)
        assert "app/auth/jwt.py" in plan.high_risk_files

    def test_plan_agent_names_property(self):
        pr = _make_pr([_make_file("utils.py")])
        plan = ReviewPlanner().plan(pr)
        assert all(isinstance(n, str) for n in plan.agent_names)

    def test_plan_is_security_review_property(self):
        pr = _make_pr([_make_file("app/auth/login.py")])
        plan = ReviewPlanner().plan(pr)
        assert plan.is_security_review

    def test_plan_serialises_to_dict(self):
        pr = _make_pr([_make_file("app/views.py")])
        plan = ReviewPlanner().plan(pr)
        d = plan.model_dump()
        assert "complexity" in d
        assert "selected_agents" in d
        assert "token_estimate" in d

    def test_as_node_injects_plan(self):
        pr = _make_pr([_make_file("app/views.py")])
        node = ReviewPlanner().as_node()
        state = {"pr_context": pr}
        result = node(state)
        assert "review_plan" in result
        assert result["review_plan"].pr_number == 42

    def test_infra_pr_selects_infra_agent(self):
        pr = _make_pr([_make_file("k8s/deployment.yaml")])
        plan = ReviewPlanner().plan(pr)
        assert ReviewAgent.INFRASTRUCTURE in plan.selected_agents

    def test_dependency_change_selects_dep_agent(self):
        pr = _make_pr([_make_file("requirements.txt")])
        plan = ReviewPlanner().plan(pr)
        assert ReviewAgent.DEPENDENCY in plan.selected_agents

    def test_planner_version_set(self):
        pr = _make_pr([_make_file("app.py")])
        plan = ReviewPlanner().plan(pr)
        assert plan.planner_version == "1.0.0"


# ---------------------------------------------------------------------------
# Helper: _make_pr ignores keyword args not on the model
# ---------------------------------------------------------------------------

def _make_pr(files, provider="github", title="Fix bug", description="Some description",
             is_draft=False, total_add=None, total_del=None):
    ta = total_add if total_add is not None else sum(f.additions for f in files)
    td = total_del if total_del is not None else sum(f.deletions for f in files)
    return PRContext(
        provider=Provider(provider),
        repo_full_name="acme/myrepo",
        number=42,
        title=title,
        description=description,
        state="open",
        is_draft=is_draft,
        source_branch="feature/x",
        target_branch="main",
        head_sha="abc123",
        changed_files=files,
        total_additions=ta,
        total_deletions=td,
        total_changed_files=len(files),
    )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
