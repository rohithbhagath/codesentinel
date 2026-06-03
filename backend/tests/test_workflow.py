"""
Unit Tests for LangGraph Workflow Orchestration

Tests:
  - Plan-based routing logic (route_to_specialists)
  - Conflict de-duplication node (resolve_conflicts)
  - Markdown synthesis and verdict node (synthesize_review)
  - Comments integration posting mock runs (post_pr_comments)
  - Workflow graph compilation check
  - Database-integrated WorkflowOrchestrator executions
"""

from __future__ import annotations

import sys
import os
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

# Adjust path to find app module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.agents.state import ReviewState
from app.agents.specialist.models import AgentFinding, AgentResult, Severity
from app.agents.review_planner.models import ReviewPlan, ReviewDepth, ReviewAgent, TokenEstimate, ComplexityScore
from app.agents.pr_ingestor.models import PRContext, Provider
from app.agents.graph import create_workflow_graph, route_to_specialists
from app.agents.nodes import resolve_conflicts, synthesize_review, post_pr_comments
from app.agents.orchestrator import WorkflowOrchestrator
from app.db.models.review_job import ReviewJob
from app.db.models.pull_request import PullRequest
from app.db.models.repository import Repository
from app.db.models.finding import Finding
from app.db.models.agent_trace import AgentTrace


# ── Specialist Branch Routing Tests ──────────────────────────────────────────

class TestWorkflowRouting:

    def test_routing_with_only_security_agent(self):
        plan = ReviewPlan(
            repo_full_name="test/repo", pr_number=1, head_sha="sha", provider="github",
            depth=ReviewDepth.STANDARD,
            complexity=ComplexityScore(score=3, rationale="...", total_files_changed=1),
            selected_agents=[ReviewAgent.SECURITY],
            token_estimate=TokenEstimate(
                diff_tokens=100, context_tokens=100, prompt_tokens=100, total_estimate=300,
                fits_32k=True, fits_128k=True, recommended_model="claude", chunking_required=False
            )
        )
        state = ReviewState(review_plan=plan)
        nodes = route_to_specialists(state)
        
        assert len(nodes) == 1
        assert "security_audit" in nodes

    def test_routing_with_logic_and_style(self):
        plan = ReviewPlan(
            repo_full_name="test/repo", pr_number=1, head_sha="sha", provider="github",
            depth=ReviewDepth.STANDARD,
            complexity=ComplexityScore(score=3, rationale="...", total_files_changed=1),
            selected_agents=[ReviewAgent.LOGIC, ReviewAgent.STYLE],
            token_estimate=TokenEstimate(
                diff_tokens=100, context_tokens=100, prompt_tokens=100, total_estimate=300,
                fits_32k=True, fits_128k=True, recommended_model="claude", chunking_required=False
            )
        )
        state = ReviewState(review_plan=plan)
        nodes = route_to_specialists(state)
        
        # logic_agent maps to bug_detector, performance, architecture
        # style_agent maps to code_quality
        assert "bug_detector" in nodes
        assert "performance" in nodes
        assert "architecture" in nodes
        assert "code_quality" in nodes
        assert len(nodes) == 4

    def test_routing_default_fallback(self):
        # Empty/None plan
        state = ReviewState(review_plan=None)
        nodes = route_to_specialists(state)
        assert nodes == ["bug_detector"]


# ── Conflict Resolution Node Tests ───────────────────────────────────────────

class TestConflictResolverNode:

    def test_de_duplicates_identical_findings(self):
        f1 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.WARNING,
            category="bug", message="Identical message", confidence=0.8
        )
        f2 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.WARNING,
            category="bug", message="Identical message", confidence=0.8
        )
        
        state = ReviewState(specialist_findings=[f1, f2])
        updated_state = resolve_conflicts(state)
        final = updated_state["final_findings"]
        
        assert len(final) == 1
        assert final[0].message == "Identical message"

    def test_merges_different_findings_on_same_line(self):
        f1 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.WARNING,
            category="bug", message="Swallowing error exception", suggestion="Add log", confidence=0.8
        )
        f2 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.CRITICAL,
            category="bug", message="Infinite loop risk", suggestion="Add break", confidence=0.9
        )
        
        state = ReviewState(specialist_findings=[f1, f2])
        updated_state = resolve_conflicts(state)
        final = updated_state["final_findings"]
        
        assert len(final) == 1
        merged = final[0]
        # Severity elevated to critical
        assert merged.severity == Severity.CRITICAL
        # Messages combined
        assert "Swallowing error" in merged.message
        assert "Infinite loop" in merged.message
        # Suggestions merged
        assert "Add log" in merged.suggestion
        assert "Add break" in merged.suggestion
        # Confidence averaged (0.8 + 0.9) / 2 = 0.85
        assert merged.confidence == 0.85


# ── Review Synthesis Node Tests ──────────────────────────────────────────────

class TestReviewSynthesizerNode:

    def test_approved_verdict_when_no_findings(self):
        state = ReviewState(final_findings=[])
        updated = synthesize_review(state)
        assert updated["verdict"] == "approved"
        assert "No issues identified" in updated["summary"]

    def test_request_changes_verdict_on_errors(self):
        f1 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.ERROR,
            category="bug", message="Error finding"
        )
        state = ReviewState(final_findings=[f1])
        updated = synthesize_review(state)
        assert updated["verdict"] == "request_changes"
        assert "Verdict:** `REQUEST CHANGES`" in updated["summary"]

    def test_comment_verdict_on_warnings(self):
        f1 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.WARNING,
            category="style", message="Style warning"
        )
        state = ReviewState(final_findings=[f1])
        updated = synthesize_review(state)
        assert updated["verdict"] == "comment"
        assert "Verdict:** `COMMENT`" in updated["summary"]


# ── Comment Posting Node Tests ───────────────────────────────────────────────

@pytest.mark.asyncio
class TestPRCommenterNode:

    @patch("app.agents.nodes.GitHubAppClient")
    async def test_posts_github_comments(self, mock_github_client_class):
        # Setup mocks
        from unittest.mock import ANY
        mock_client = MagicMock()
        mock_client._get_auth_headers = AsyncMock(return_value={"Authorization": "token test_token"})
        mock_client.create_pull_request_review_comment = AsyncMock()
        mock_github_client_class.return_value = mock_client

        pr_ctx = PRContext(
            provider=Provider.GITHUB, repo_full_name="org/repo", number=42, title="PR",
            state="open", source_branch="feat", target_branch="main", head_sha="sha123"
        )
        f1 = AgentFinding(
            file_path="app.py", line_number=10, severity=Severity.WARNING,
            category="bug", message="Inline comment payload"
        )
        state = ReviewState(
            provider="github", repo_full_name="org/repo", number=42, installation_id=123,
            final_findings=[f1], summary="Markdown Summary", pr_context=pr_ctx
        )

        # Mock general comments HTTP post endpoint
        with patch("httpx.AsyncClient.post") as mock_post:
            mock_post.return_value = MagicMock(status_code=201)
            
            await post_pr_comments(state)
            
            # Verify general comment posted
            mock_post.assert_called_once()
            # Verify inline comment posted via client
            mock_client.create_pull_request_review_comment.assert_called_once_with(
                installation_id=123, owner="org", repo="repo", pull_number=42,
                commit_id="sha123", path="app.py", line=10, body=ANY
            )


# ── Workflow Compilation Tests ───────────────────────────────────────────────

def test_graph_compiles_successfully():
    graph = create_workflow_graph()
    assert graph is not None
    compiled = graph.compile()
    assert compiled is not None


# ── Orchestrator Integration Tests ───────────────────────────────────────────

@pytest.mark.asyncio
class TestWorkflowOrchestrator:

    async def test_execute_review_lifecycle(self):
        # 1. Setup mock database session and objects
        mock_session = AsyncMock()
        
        job_id = uuid.uuid4()
        repo = Repository(provider="github", full_name="owner/repo")
        pr = PullRequest(number=100, repository=repo)
        job = ReviewJob(id=job_id, pull_request=pr, commit_sha="headsha")
        
        # Mock database select result
        mock_res = MagicMock()
        mock_res.scalars.return_value.first.return_value = job
        mock_session.execute.return_value = mock_res
        
        orchestrator = WorkflowOrchestrator(session=mock_session)

        # 2. Mock compiled LangGraph workflow execution stream
        mock_compiled = AsyncMock()
        
        # Mock stream results
        async def mock_astream(*args, **kwargs):
            yield {"pr_ingestor": {"pr_context": "mock_ctx"}}
            yield {"review_planner": {"review_plan": "mock_plan"}}
            yield {"conflict_resolver": {"final_findings": [
                AgentFinding(
                    file_path="src/main.py", line_number=5, severity=Severity.ERROR,
                    category="bug", message="Logged error finding", confidence=1.0
                )
            ]}}

        mock_compiled.astream = mock_astream
        
        # Mock final state retrieval
        mock_state = MagicMock()
        mock_state.values = {
            "final_findings": [
                AgentFinding(
                    file_path="src/main.py", line_number=5, severity=Severity.ERROR,
                    category="bug", message="Logged error finding", confidence=1.0
                )
            ]
        }
        mock_compiled.aget_state.return_value = mock_state
        
        # Inject mock compiled workflow
        orchestrator.workflow = mock_compiled

        # 3. Run execution
        state = await orchestrator.execute_review(review_job_id=job_id, installation_id=999)
        
        # 4. Verify assertions
        # Verify job status was updated
        assert job.status == "completed"
        
        # Verify DB calls for commit, tracing and findings
        assert mock_session.commit.call_count >= 2
        
        # Check added objects (Traces and Findings)
        added_objects = [call[0][0] for call in mock_session.add.call_args_list]
        
        # Must have created AgentTrace logs
        traces = [o for o in added_objects if isinstance(o, AgentTrace)]
        assert len(traces) == 3
        assert any(t.node_name == "pr_ingestor" for t in traces)
        assert any(t.node_name == "conflict_resolver" for t in traces)
        
        # Must have created a Finding log
        findings = [o for o in added_objects if isinstance(o, Finding)]
        assert len(findings) == 1
        assert findings[0].file_path == "src/main.py"
        assert findings[0].line_number == 5
        assert findings[0].severity == "error"
