"""
LangGraph Review Nodes

Implements helper nodes for conflict resolution, summary synthesis, provider commenting,
and telemetry feedback.
"""

from __future__ import annotations

import logging
import httpx
from typing import Any, Dict, List
from app.agents.state import ReviewState
from app.agents.specialist.models import AgentFinding, Severity
from app.integrations.github.client import GitHubAppClient
from app.integrations.gitlab.client import GitLabClient

logger = logging.getLogger(__name__)


# ── Node 1: Conflict Resolver ────────────────────────────────────────────────

def resolve_conflicts(state: ReviewState) -> Dict[str, Any]:
    """
    De-duplicates overlapping findings from multiple specialist agents.
    If multiple agents flag the same file and line with the same category,
    we merge them, keeping the highest severity and combining recommendations.
    """
    findings: List[AgentFinding] = state.get("specialist_findings") or []
    resolved: List[AgentFinding] = []
    seen: Dict[tuple, AgentFinding] = {}

    severity_order = ["info", "warning", "error", "critical"]

    for f in findings:
        # De-duplicate by file, line number, and category
        key = (f.file_path, f.line_number, f.category)
        if key not in seen:
            # Copy finding to avoid mutating original list item directly
            f_copy = f.model_copy()
            seen[key] = f_copy
            resolved.append(f_copy)
        else:
            existing = seen[key]
            # Elevate severity if the new finding is higher
            new_idx = severity_order.index(f.severity.value)
            existing_idx = severity_order.index(existing.severity.value)
            if new_idx > existing_idx:
                existing.severity = f.severity

            # Merge messages
            if f.message not in existing.message:
                existing.message += f" | Also: {f.message}"

            # Merge suggestions
            if f.suggestion and f.suggestion not in (existing.suggestion or ""):
                if existing.suggestion:
                    existing.suggestion += f" | Alternatively: {f.suggestion}"
                else:
                    existing.suggestion = f.suggestion

            # Average the confidence
            existing.confidence = round((existing.confidence + f.confidence) / 2.0, 4)

    logger.info(f"[ConflictResolver] Reduced findings from {len(findings)} to {len(resolved)}")
    return {**state, "final_findings": resolved}


# ── Node 2: Review Synthesizer ───────────────────────────────────────────────

def synthesize_review(state: ReviewState) -> Dict[str, Any]:
    """
    Summarizes findings and computes overall review verdict.
    """
    findings = state.get("final_findings") or []

    # Decide overall PR verdict
    # Default is approved. Any warnings make it comment. Errors make it request changes.
    verdict = "approved"
    if any(f.severity in (Severity.CRITICAL, Severity.ERROR) for f in findings):
        verdict = "request_changes"
    elif findings:
        verdict = "comment"

    # Build Markdown Summary Report
    summary_lines = [
        "# CodeSentinel Review Summary",
        "",
        f"**Verdict:** `{verdict.upper().replace('_', ' ')}`",
        f"**Total Findings:** {len(findings)}",
        "",
    ]

    # Metrics breakdowns
    sevs = {"critical": 0, "error": 0, "warning": 0, "info": 0}
    cats: Dict[str, int] = {}
    
    for f in findings:
        sevs[f.severity.value] = sevs.get(f.severity.value, 0) + 1
        cats[f.category] = cats.get(f.category, 0) + 1

    summary_lines.append("### Findings Breakdown")
    for sev in ["critical", "error", "warning", "info"]:
        if sevs[sev] > 0:
            summary_lines.append(f"- **{sev.capitalize()}**: {sevs[sev]}")
    summary_lines.append("")

    summary_lines.append("### Category Breakdown")
    for cat, count in cats.items():
        summary_lines.append(f"- **{cat.capitalize()}**: {count}")
    summary_lines.append("")

    if findings:
        summary_lines.append("### Top Key Findings")
        for i, f in enumerate(findings[:10]):
            line_str = f"L{f.line_number}" if f.line_number else "File-level"
            summary_lines.append(f"{i+1}. **{f.file_path} ({line_str})** `[{f.severity.value.upper()}]`:")
            summary_lines.append(f"   {f.message}")
            if f.suggestion:
                summary_lines.append(f"   *Suggestion:* {f.suggestion}")
            summary_lines.append("")
    else:
        summary_lines.append("🎉 **No issues identified!** Code matches CodeSentinel standards.")

    summary = "\n".join(summary_lines)
    logger.info(f"[ReviewSynthesizer] Synthesized summary with verdict: {verdict}")
    return {**state, "summary": summary, "verdict": verdict}


# ── Node 3: PR Commenter ─────────────────────────────────────────────────────

async def post_pr_comments(state: ReviewState) -> Dict[str, Any]:
    """
    Submits inline and summary comments back to the respective git provider.
    """
    provider = state.get("provider", "").lower()
    repo = state.get("repo_full_name", "")
    number = state.get("number", 0)
    installation_id = state.get("installation_id")
    final_findings = state.get("final_findings") or []
    summary = state.get("summary", "")
    pr_context = state.get("pr_context")

    if not pr_context:
        logger.error("[PRCommenter] Missing PRContext in state. Cannot post comments.")
        return state

    if "/" not in repo:
        logger.error(f"[PRCommenter] Invalid repository path: {repo}")
        return state

    owner, repo_name = repo.split("/", 1)
    commit_sha = pr_context.head_sha

    # ── GitHub Comments ───────────────────────────────────────────────────────
    if provider == "github":
        if not installation_id:
            logger.warning("[PRCommenter] Missing installation_id. Skipping GitHub comments.")
            return state

        client = GitHubAppClient()
        try:
            # 1. Post General Summary Comment on PR Issue timeline
            headers = await client._get_auth_headers(installation_id)
            async with httpx.AsyncClient() as http_client:
                url = f"{client.api_url}/repos/{owner}/{repo_name}/issues/{number}/comments"
                res = await http_client.post(url, json={"body": summary}, headers=headers)
                if res.status_code != 201:
                    logger.error(f"Failed to post GitHub summary comment: {res.text}")

            # 2. Post Line-Specific Inline comments
            for f in final_findings:
                if f.file_path and f.line_number:
                    body = f"**[{f.severity.value.upper()}] {f.category.upper()}**\n\n{f.message}"
                    if f.suggestion:
                        body += f"\n\n```suggestion\n{f.suggestion}\n```"

                    try:
                        await client.create_pull_request_review_comment(
                            installation_id=installation_id,
                            owner=owner,
                            repo=repo_name,
                            pull_number=number,
                            commit_id=commit_sha,
                            path=f.file_path,
                            line=f.line_number,
                            body=body,
                        )
                    except Exception as e:
                        # Log and proceed as inline comments might fall outside PR diff lines
                        logger.warning(f"Bypassed inline GitHub comment on {f.file_path}:{f.line_number}: {e}")
        except Exception as e:
            logger.error(f"GitHub PR commenter failed: {e}")

    # ── GitLab Comments ───────────────────────────────────────────────────────
    elif provider == "gitlab":
        client = GitLabClient()
        try:
            # 1. Post General Summary Discussion Thread
            client.create_merge_request_discussion(
                project_id=repo,
                mr_iid=number,
                body=summary,
            )

            # 2. Post Line-Specific Inline comments
            base_sha = pr_context.base_sha or commit_sha
            start_sha = pr_context.base_sha or commit_sha

            for f in final_findings:
                if f.file_path and f.line_number:
                    body = f"**[{f.severity.value.upper()}] {f.category.upper()}**\n\n{f.message}"
                    if f.suggestion:
                        body += f"\n\n```suggestion\n{f.suggestion}\n```"

                    try:
                        client.create_merge_request_discussion(
                            project_id=repo,
                            mr_iid=number,
                            body=body,
                            file_path=f.file_path,
                            line_number=f.line_number,
                            commit_sha=commit_sha,
                            base_sha=base_sha,
                            start_sha=start_sha,
                        )
                    except Exception as e:
                        logger.warning(f"Bypassed GitLab MR comment on {f.file_path}:{f.line_number}: {e}")
        except Exception as e:
            logger.error(f"GitLab MR commenter failed: {e}")

    return state


# ── Node 4: Learning Feedback ───────────────────────────────────────────────

async def log_learning_feedback(state: ReviewState) -> ReviewState:
    """
    Traces token calculations, runtimes, and gathers metrics to feed back into the planning system.
    """
    review_plan = state.get("review_plan")
    specialist_results = state.get("specialist_results") or []
    
    total_findings = len(state.get("final_findings") or [])
    total_time_ms = sum(r.elapsed_ms for r in specialist_results)

    logger.info(
        f"[LearningFeedbackNode] PR#{state.get('number')} finished. "
        f"Selected agents: {len(specialist_results)}. Total findings: {total_findings}. "
        f"Specialists time: {total_time_ms}ms."
    )
    
    if review_plan and review_plan.token_estimate:
        logger.info(
            f"[LearningFeedbackNode] Estimated cost: ${review_plan.token_estimate.estimated_cost_usd:.4f}. "
            f"Recommended model: {review_plan.token_estimate.recommended_model}"
        )

    return state
