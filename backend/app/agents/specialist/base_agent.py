"""
Base Specialist Agent

Defines the abstract BaseSpecialistAgent class from which all specialist agents inherit.
Handles LLM initialization, prompt construction, AST analysis invocation, and LangGraph node wrapping.
"""

from __future__ import annotations

import abc
import os
import time
from typing import Any, Dict, List, Optional
from langchain_anthropic import ChatAnthropic
from pydantic import BaseModel, Field
from app.agents.pr_ingestor.models import PRContext
from app.agents.review_planner.models import ReviewPlan, ReviewAgent
from app.agents.specialist.models import AgentFinding, AgentResult, Severity
from app.agents.specialist.ast_analyzer import analyze_file


class LLMFindingsList(BaseModel):
    """Container model for structured output from the LLM."""
    findings: List[AgentFinding] = Field(default_factory=list, description="List of review findings")
    summary: str = Field(description="Overall narrative summary of this agent's analysis")


class BaseSpecialistAgent(abc.ABC):
    """
    Abstract base class for all specialist reviewer agents.
    Provides standard wrappers for LLM execution and LangGraph node adaptation.
    """

    def __init__(self, llm: Optional[ChatAnthropic] = None) -> None:
        self.llm = llm or ChatAnthropic(
            model_name="claude-3-5-sonnet-20241022",
            temperature=0.0,
            api_key=os.getenv("ANTHROPIC_API_KEY", "mock_key"),  # fallback for testing
        )
        # Configure structured output model
        self.structured_llm = self.llm.with_structured_output(LLMFindingsList)

    @property
    @abc.abstractmethod
    def agent_name(self) -> str:
        """The name of the agent (e.g., BugDetectorAgent)."""
        pass

    @property
    @abc.abstractmethod
    def agent_key(self) -> str:
        """The identifier string of this agent corresponding to the ReviewAgent enum/key."""
        pass

    @property
    @abc.abstractmethod
    def category_filter(self) -> str:
        """The primary category this agent targets (e.g. bug, security)."""
        pass

    @abc.abstractmethod
    def _build_prompt(self, pr_context: PRContext, review_plan: Optional[ReviewPlan] = None) -> str:
        """Build the specialized prompt for the LLM based on PR context and review plan."""
        pass

    async def analyze(
        self,
        pr_context: PRContext,
        review_plan: Optional[ReviewPlan] = None,
    ) -> AgentResult:
        """
        Run the specialist review, combining static AST checks with Claude LLM review.
        """
        start_time = time.time()
        
        # 1. Run deterministic AST static analysis on changed files
        ast_findings: List[AgentFinding] = []
        for file_change in pr_context.changed_files:
            try:
                # Only check Python files for AST; others are skipped internally
                file_findings = analyze_file(file_change)
                # Filter findings matching the category this agent is concerned with
                # e.g., BugDetectorAgent only keeps 'bug' category findings
                filtered = [f for f in file_findings if f.category == self.category_filter]
                # Attach agent name
                for f in filtered:
                    f.rule_id = f"{self.agent_name.upper()}-AST-{f.rule_id or 'GENERIC'}"
                ast_findings.extend(filtered)
            except Exception as e:
                # Log and proceed to ensure resilience
                import logging
                logging.getLogger(self.__class__.__name__).warning(
                    f"AST check failed for {file_change.filename}: {e}"
                )

        # 2. Prepare context and prompt for the LLM
        prompt = self._build_prompt(pr_context, review_plan)

        # 3. Query Anthropic Claude with structured output
        llm_findings: List[AgentFinding] = []
        summary = "No significant issues found."
        
        try:
            # Check if there are any actual changes to analyze
            if pr_context.changed_files:
                response = await self.structured_llm.ainvoke(prompt)
                llm_findings = response.findings
                summary = response.summary
                
                # Tag LLM findings with the agent name
                for f in llm_findings:
                    f.rule_id = f"{self.agent_name.upper()}-LLM-{f.rule_id or 'GENERIC'}"
            else:
                summary = "Skipped review because no files were changed in the PR context."
        except Exception as e:
            import logging
            logging.getLogger(self.__class__.__name__).error(
                f"LLM call failed for {self.agent_name}: {e}"
            )
            summary = f"Error running LLM analysis: {str(e)}"
            # Generate a warning finding about the analysis failing
            ast_findings.append(
                AgentFinding(
                    file_path="PR_CONTEXT",
                    line_number=None,
                    severity=Severity.WARNING,
                    category=self.category_filter,
                    message=f"LLM analysis failed for {self.agent_name}. Review may be incomplete.",
                    suggestion="Verify Anthropic API connectivity or review logs.",
                    rule_id=f"{self.agent_name.upper()}-ERROR",
                    confidence=1.0,
                )
            )

        # 4. Merge results (de-duplicate or combine AST and LLM findings)
        all_findings = self._merge_findings(ast_findings, llm_findings)

        elapsed_ms = int((time.time() - start_time) * 1000)
        
        return AgentResult(
            agent_name=self.agent_name,
            findings=all_findings,
            summary=summary,
            elapsed_ms=elapsed_ms,
        )

    def as_node(self):
        """
        Returns a LangGraph compatible async node function.
        Only executes if the agent is in the review plan's selected_agents.
        """
        async def _node(state: Dict[str, Any]) -> Dict[str, Any]:
            review_plan: Optional[ReviewPlan] = state.get("review_plan")
            pr_context: Optional[PRContext] = state.get("pr_context")

            if not pr_context:
                raise ValueError("PRContext is missing from state in LangGraph node execution.")

            # Skip execution if a plan exists and this agent is NOT selected
            if review_plan and not self._is_selected(review_plan):
                # Pass through state unchanged
                return state

            # Execute review
            agent_result = await self.analyze(pr_context, review_plan)

            # Update findings list in state
            findings_list = list(state.get("specialist_findings", []))
            findings_list.extend(agent_result.findings)

            # Store the full result specifically under this agent's snake_case name key,
            # and append to the shared list of results.
            state_key = f"{self.agent_name.lower()}_result"
            results_list = list(state.get("specialist_results", []))
            results_list.append(agent_result)

            return {
                **state,
                state_key: agent_result,
                "specialist_findings": findings_list,
                "specialist_results": results_list,
            }

        return _node

    # ── Private / Helper methods ──────────────────────────────────────────────

    def _is_selected(self, review_plan: ReviewPlan) -> bool:
        """
        Checks if this agent is selected in the review plan.
        Matches agent_key with planner's selected_agents.
        """
        selected_values = [a.value for a in review_plan.selected_agents]
        # Allow class name snake_case or exact matching of agent_key
        return (
            self.agent_key in selected_values
            or f"{self.agent_key}_agent" in selected_values
            or self.agent_name.lower() in selected_values
        )

    def _merge_findings(self, ast_findings: List[AgentFinding], llm_findings: List[AgentFinding]) -> List[AgentFinding]:
        """
        Merge and de-duplicate AST findings and LLM findings.
        If an AST finding and LLM finding target the same file and line with the same message, keep one.
        """
        seen = set()
        merged: List[AgentFinding] = []
        
        for f in ast_findings + llm_findings:
            key = (f.file_path, f.line_number, f.message.strip().lower()[:50])
            if key not in seen:
                seen.add(key)
                merged.append(f)
        return merged

    def _format_pr_diffs(self, pr_context: PRContext) -> str:
        """Helper to format pull request changes into a concise text block for the LLM."""
        diff_blocks = []
        for file in pr_context.changed_files:
            diff_blocks.append(f"=== File: {file.filename} (Status: {file.status.value}) ===")
            if file.patch:
                diff_blocks.append(file.patch)
            else:
                for hunk in file.hunks:
                    diff_blocks.append(f"Hunk: {hunk.hunk_header}")
                    diff_blocks.append(hunk.raw_diff)
            diff_blocks.append("\n")
        return "\n".join(diff_blocks)
