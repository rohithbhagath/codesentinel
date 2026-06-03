"""
LangGraph Review Workflow

Compiles the CodeSentinel review workflow graph declaring nodes, parallel execution paths,
and fan-in/fan-out routing logic.
"""

from __future__ import annotations

from typing import List
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver

from app.agents.state import ReviewState
from app.agents.pr_ingestor.agent import PRIngestorAgent
from app.agents.review_planner.planner import ReviewPlanner
from app.agents.specialist import (
    BugDetectorAgent, SecurityAuditAgent, PerformanceAgent, CodeQualityAgent,
    TestCoverageAgent, ArchitectureAgent, DocumentationAgent
)
from app.agents.nodes import (
    resolve_conflicts, synthesize_review, post_pr_comments, log_learning_feedback
)


def route_to_specialists(state: ReviewState) -> List[str]:
    """
    Conditional routing function: parses ReviewPlan from state to determine
    which specialist agents are scheduled to run in parallel.
    """
    plan = state.get("review_plan")
    if not plan or not plan.selected_agents:
        # Default safety net: run BugDetector
        return ["bug_detector"]

    selected_values = [a.value for a in plan.selected_agents]
    nodes = []

    # Map selected agent enums/strings to graph node names
    # BugDetector, Performance, and Architecture map to logic/sql selections
    if "logic_agent" in selected_values or "sql_agent" in selected_values:
        nodes.append("bug_detector")
        nodes.append("performance")
        nodes.append("architecture")
    if "security_agent" in selected_values:
        nodes.append("security_audit")
    if "style_agent" in selected_values:
        nodes.append("code_quality")
    if "test_coverage_agent" in selected_values:
        nodes.append("test_coverage")
    if "documentation_agent" in selected_values:
        nodes.append("documentation")

    # Ensure we return at least one node to prevent workflow deadlocks
    if not nodes:
        nodes.append("bug_detector")

    # De-duplicate to prevent duplicate scheduling
    return list(set(nodes))


# ── Create and Compile Graph ──────────────────────────────────────────────────

def create_workflow_graph() -> StateGraph:
    """
    Builds the complete review workflow state graph.
    """
    # 1. Initialize StateGraph with our TypedDict ReviewState
    workflow = StateGraph(ReviewState)

    # 2. Add all workflow nodes
    workflow.add_node("pr_ingestor", PRIngestorAgent().as_node())
    workflow.add_node("review_planner", ReviewPlanner().as_node())
    
    # Specialist reviewer agents
    workflow.add_node("bug_detector", BugDetectorAgent().as_node())
    workflow.add_node("security_audit", SecurityAuditAgent().as_node())
    workflow.add_node("performance", PerformanceAgent().as_node())
    workflow.add_node("code_quality", CodeQualityAgent().as_node())
    workflow.add_node("test_coverage", TestCoverageAgent().as_node())
    workflow.add_node("architecture", ArchitectureAgent().as_node())
    workflow.add_node("documentation", DocumentationAgent().as_node())
    
    # Process management and commenting nodes
    workflow.add_node("conflict_resolver", resolve_conflicts)
    workflow.add_node("review_synthesizer", synthesize_review)
    workflow.add_node("pr_commenter", post_pr_comments)
    workflow.add_node("learning_feedback", log_learning_feedback)

    # 3. Add edges representing execution paths
    # Sequential starting path
    workflow.add_edge(START, "pr_ingestor")
    workflow.add_edge("pr_ingestor", "review_planner")

    # Fan-out: Conditional routing from planner to parallel specialist agents
    workflow.add_conditional_edges(
        "review_planner",
        route_to_specialists,
        {
            "bug_detector": "bug_detector",
            "security_audit": "security_audit",
            "performance": "performance",
            "code_quality": "code_quality",
            "test_coverage": "test_coverage",
            "architecture": "architecture",
            "documentation": "documentation",
        }
    )

    # Fan-in: Map all parallel specialist nodes back to the single ConflictResolver node
    workflow.add_edge("bug_detector", "conflict_resolver")
    workflow.add_edge("security_audit", "conflict_resolver")
    workflow.add_edge("performance", "conflict_resolver")
    workflow.add_edge("code_quality", "conflict_resolver")
    workflow.add_edge("test_coverage", "conflict_resolver")
    workflow.add_edge("architecture", "conflict_resolver")
    workflow.add_edge("documentation", "conflict_resolver")

    # Sequential ending path
    workflow.add_edge("conflict_resolver", "review_synthesizer")
    workflow.add_edge("review_synthesizer", "pr_commenter")
    workflow.add_edge("pr_commenter", "learning_feedback")
    workflow.add_edge("learning_feedback", END)

    return workflow


def compile_workflow():
    """
    Compiles the graph with MemorySaver checkpointer for state persistence.
    """
    memory = MemorySaver()
    return create_workflow_graph().compile(checkpointer=memory)
