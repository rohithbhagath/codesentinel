"""
Workflow Orchestrator

Manages database states, runs the compiled LangGraph code review, streams step events,
and records telemetry trace logs and findings into PostgreSQL.
"""

from __future__ import annotations

import logging
import traceback
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models.review_job import ReviewJob
from app.db.models.pull_request import PullRequest
from app.db.models.repository import Repository
from app.db.models.finding import Finding
from app.db.models.agent_trace import AgentTrace

from app.agents.graph import compile_workflow
from app.agents.state import ReviewState

logger = logging.getLogger(__name__)


class WorkflowOrchestrator:
    """
    Executes the LangGraph review workflow for a ReviewJob, synchronizing state with the database.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.workflow = compile_workflow()

    async def execute_review(
        self,
        review_job_id: uuid.UUID,
        installation_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Loads the PR metadata, sets job status to running, invokes the LangGraph,
        logs trace updates in real-time, and persists findings on completion.
        """
        # 1. Fetch ReviewJob with eager loaded PR and Repository details
        stmt = (
            select(ReviewJob)
            .options(
                selectinload(ReviewJob.pull_request)
                .selectinload(PullRequest.repository)
            )
            .where(ReviewJob.id == review_job_id)
        )
        res = await self.session.execute(stmt)
        job = res.scalars().first()

        if not job:
            raise ValueError(f"ReviewJob with ID {review_job_id} not found.")

        pr: PullRequest = job.pull_request
        repo: Repository = pr.repository

        logger.info(f"[Orchestrator] Launching review workflow for Job: {job.id} (PR #{pr.number})")

        # 2. Mark job as running in the database
        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        await self.session.commit()

        # 3. Assemble workflow input values
        inputs: ReviewState = {
            "provider": repo.provider,
            "repo_full_name": repo.full_name,
            "number": pr.number,
            "installation_id": installation_id,
            "review_job_id": str(job.id),
            "pr_context": None,
            "review_plan": None,
            "specialist_findings": [],
            "specialist_results": [],
            "static_analysis_results": {},
            "final_findings": [],
            "summary": "",
            "verdict": "approved",
        }

        config = {"configurable": {"thread_id": str(job.id)}}
        
        try:
            # 4. Stream graph events in real-time to capture agent execution steps
            async for event in self.workflow.astream(inputs, config=config):
                for node_name, state_update in event.items():
                    logger.info(f"[Orchestrator] Node completed: {node_name}")
                    
                    # Capture basic stats for trace log
                    findings_count = 0
                    if isinstance(state_update, dict):
                        # Calculate findings generated in this step
                        f_list = state_update.get("specialist_findings") or state_update.get("final_findings") or []
                        findings_count = len(f_list)

                    # Log execution step to the database as an AgentTrace
                    trace = AgentTrace(
                        review_job_id=job.id,
                        node_name=node_name,
                        input={"node": node_name},
                        output={
                            "findings_count": findings_count,
                            "updated_keys": list(state_update.keys()) if isinstance(state_update, dict) else [],
                        },
                        duration_ms=0,
                    )
                    self.session.add(trace)
                    await self.session.flush()

            # 5. Extract final completed state
            final_state = await self.workflow.aget_state(config)
            state_dict = final_state.values

            # Save summary and verdict
            job.summary = state_dict.get("summary", "")
            job.verdict = state_dict.get("verdict", "approved")

            # 6. Save findings to DB
            final_findings = state_dict.get("final_findings") or []
            for f in final_findings:
                db_finding = Finding(
                    review_job_id=job.id,
                    file_path=f.file_path,
                    line_number=f.line_number,
                    severity=f.severity.value,
                    category=f.category,
                    message=f.message,
                    code_snippet=f.code_snippet,
                    suggestion=f.suggestion,
                    rule_id=f.rule_id,
                )
                self.session.add(db_finding)

            # 7. Update Job Status to completed
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            await self.session.commit()
            
            logger.info(f"[Orchestrator] Review workflow completed successfully for Job: {job.id}")
            return state_dict

        except Exception as e:
            # 8. Handle failures: rollback and update job status
            await self.session.rollback()
            
            logger.error(f"[Orchestrator] Workflow failed for Job {job.id}: {e}\n{traceback.format_exc()}")
            
            # Re-fetch in new transaction to update status
            res = await self.session.execute(stmt)
            job = res.scalars().first()
            if job:
                job.status = "failed"
                job.completed_at = datetime.now(timezone.utc)
                await self.session.commit()
                
            raise e
