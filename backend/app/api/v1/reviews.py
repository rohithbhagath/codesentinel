"""
Reviews Router

Handles manual triggers, listing reviews, and fetching reports/summaries.
"""

import uuid
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.db.models.user import User
from app.db.models.repository import Repository
from app.db.models.pull_request import PullRequest
from app.db.models.review_job import ReviewJob
from app.db.models.finding import Finding
from app.api.deps import get_current_user, require_role, check_rate_limit

router = APIRouter(prefix="/review", tags=["reviews"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class TriggerReviewRequest(BaseModel):
    repo_full_name: str = Field(..., description="The full path/name of the repository (e.g., 'owner/repo').")
    pr_number: int = Field(..., description="The pull request number.")
    commit_sha: Optional[str] = Field(None, description="Specific commit SHA. If omitted, uses 'main'.")


class FindingResponse(BaseModel):
    id: uuid.UUID
    file_path: str
    line_number: Optional[int] = None
    severity: str
    category: str
    message: str
    code_snippet: Optional[str] = None
    suggestion: Optional[str] = None
    rule_id: str

    class Config:
        from_attributes = True


class ReviewJobResponse(BaseModel):
    id: uuid.UUID
    pull_request_id: uuid.UUID
    pr_id: Optional[str] = None
    status: str
    trigger_type: str
    commit_sha: str
    celery_task_id: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    verdict: Optional[str] = None
    complexity_score: Optional[int] = None
    review_depth: Optional[str] = None
    findings: List[FindingResponse] = []

    class Config:
        from_attributes = True


class SummaryResponse(BaseModel):
    job_id: uuid.UUID
    verdict: str
    summary: str


class PaginatedReviewsResponse(BaseModel):
    items: List[ReviewJobResponse]
    total: int
    page: int
    size: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

# Global dictionary for keeping track of triggered mock jobs in dev mode
import datetime
MOCK_JOBS = {}

def populate_mock_jobs():
    if MOCK_JOBS:
        return
    
    job_id_1 = uuid.UUID("11111111-1111-1111-1111-111111111111")
    job_id_2 = uuid.UUID("22222222-2222-2222-2222-222222222222")
    job_id_3 = uuid.UUID("33333333-3333-3333-3333-333333333333")
    
    MOCK_JOBS[job_id_1] = {
        "job": {
            "id": job_id_1,
            "pull_request_id": uuid.UUID("10000000-0000-0000-0000-000000000001"),
            "pr_id": "pr-gh-001",
            "status": "completed",
            "trigger_type": "manual",
            "commit_sha": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2",
            "celery_task_id": "task-uuid-1",
            "started_at": (datetime.datetime.now() - datetime.timedelta(minutes=30)).isoformat(),
            "completed_at": (datetime.datetime.now() - datetime.timedelta(minutes=28)).isoformat(),
            "created_at": (datetime.datetime.now() - datetime.timedelta(minutes=31)).isoformat(),
            "verdict": "changes_requested",
            "complexity_score": 4,
            "review_depth": "deep"
        },
        "findings": [
            {
                "id": uuid.UUID("f1111111-1111-1111-1111-111111111111"),
                "file_path": "backend/app/api/v1/auth.py",
                "line_number": 45,
                "severity": "critical",
                "category": "security",
                "message": "Hardcoded JWT secret detected. This allows attackers to forge authorization tokens and access administrative endpoints.",
                "code_snippet": "SECRET_KEY = \"codesentinel_jwt_secret_key_change_me_in_prod\"",
                "suggestion": "Read the secret key from environment variables or a secrets manager:\n\n```python\nSECRET_KEY = os.getenv(\"SECRET_KEY\")\nif not SECRET_KEY:\n    raise ValueError(\"SECRET_KEY env var is required\")\n```",
                "rule_id": "hardcoded-secret"
            },
            {
                "id": uuid.UUID("f1111111-2222-2222-2222-222222222222"),
                "file_path": "backend/main.py",
                "line_number": 23,
                "severity": "high",
                "category": "bug",
                "message": "Potential race condition in webhook validation. Multi-threaded execution may cause verification token checks to pass prematurely.",
                "code_snippet": "if not verify_signature(token):\n    raise HTTPException(status_code=400)",
                "suggestion": "Use hmac.compare_digest for secure constant-time comparisons:\n\n```python\nimport hmac\nif not hmac.compare_digest(token, expected_token):\n    raise HTTPException(status_code=401)\n```",
                "rule_id": "insecure-compare"
            },
            {
                "id": uuid.UUID("f1111111-3333-3333-3333-333333333333"),
                "file_path": "frontend/src/App.tsx",
                "line_number": 102,
                "severity": "low",
                "category": "quality",
                "message": "Unused import statement. Clean up imports to optimize bundle sizes and code readability.",
                "code_snippet": "import { useState, useEffect, useCallback } from 'react';",
                "suggestion": "Remove unused callback import if it's not referenced in the file.",
                "rule_id": "unused-import"
            }
        ],
        "summary": {
            "job_id": job_id_1,
            "verdict": "changes_requested",
            "summary": "## CodeSentinel Review Summary\n\n### Overview\nWe analyzed the latest manual trigger and identified **1 Critical security vulnerability**, **1 High severity bug**, and **1 Low quality issue**.\n\n### Critical Findings\n* **Hardcoded JWT Secret** in `auth.py:45` (Security)\n  * *Risk*: Attackers can sign arbitrary tokens and bypass RBAC.\n  * *Fix*: Move to environment variable configurations.\n\n### Recommendation\nWe recommend **Requesting Changes** until the security issues are addressed."
        }
    }
    
    MOCK_JOBS[job_id_2] = {
        "job": {
            "id": job_id_2,
            "pull_request_id": uuid.UUID("10000000-0000-0000-0000-000000000002"),
            "pr_id": "pr-gh-002",
            "status": "completed",
            "trigger_type": "webhook",
            "commit_sha": "f6e5d4c3b2a1f6e5d4c3b2a1f6e5d4c3b2a1f6e5",
            "celery_task_id": "task-uuid-2",
            "started_at": (datetime.datetime.now() - datetime.timedelta(hours=2)).isoformat(),
            "completed_at": (datetime.datetime.now() - datetime.timedelta(hours=1, minutes=58)).isoformat(),
            "created_at": (datetime.datetime.now() - datetime.timedelta(hours=2, minutes=5)).isoformat(),
            "verdict": "approved",
            "complexity_score": 2,
            "review_depth": "standard"
        },
        "findings": [],
        "summary": {
            "job_id": job_id_2,
            "verdict": "approved",
            "summary": "## CodeSentinel Review Summary\n\n### Overview\nNo significant issues or defects were identified in this pull request! The code adheres to all style guidelines and security patterns.\n\n### Verdict\n**Approved!** Great work."
        }
    }
    
    MOCK_JOBS[job_id_3] = {
        "job": {
            "id": job_id_3,
            "pull_request_id": uuid.UUID("10000000-0000-0000-0000-000000000003"),
            "pr_id": "pr-gl-001",
            "status": "running",
            "trigger_type": "webhook",
            "commit_sha": "9e8d7c6b5a4b9e8d7c6b5a4b9e8d7c6b5a4b9e8d",
            "celery_task_id": "task-uuid-3",
            "started_at": (datetime.datetime.now() - datetime.timedelta(seconds=15)).isoformat(),
            "completed_at": None,
            "created_at": (datetime.datetime.now() - datetime.timedelta(seconds=20)).isoformat(),
            "verdict": None,
            "complexity_score": 1,
            "review_depth": "shallow"
        },
        "findings": [],
        "summary": {
            "job_id": job_id_3,
            "verdict": "comment",
            "summary": "Review job is currently running static analysis and LLM agents..."
        }
    }


@router.post("/trigger", response_model=ReviewJobResponse, status_code=status.HTTP_201_CREATED)
async def trigger_review(
    request: TriggerReviewRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role(["admin", "developer"])),
    _rate_limit: None = Depends(check_rate_limit(limit=30, window_seconds=60))
):
    """
    Manually triggers a code review for a given repository and PR.
    Dispatches a background worker task using Celery.
    """
    if db is None:
        populate_mock_jobs()
        job_id = uuid.uuid4()
        pr_id = uuid.uuid4()
        commit_sha = request.commit_sha or "9e8d7c6b5a4b9e8d7c6b5a4b9e8d7c6b5a4b9e8d"
        
        job_data = {
            "id": job_id,
            "pull_request_id": pr_id,
            "pr_id": "pr-manual-001",
            "status": "completed",
            "trigger_type": "manual",
            "commit_sha": commit_sha,
            "celery_task_id": f"task-{uuid.uuid4()}",
            "started_at": datetime.datetime.now().isoformat(),
            "completed_at": datetime.datetime.now().isoformat(),
            "created_at": datetime.datetime.now().isoformat(),
            "verdict": "approve",
            "complexity_score": 3,
            "review_depth": "standard",
            "findings": [
                FindingResponse(
                    id=uuid.uuid4(),
                    file_path="backend/app/api/v1/reviews.py",
                    line_number=82,
                    severity="medium",
                    category="performance",
                    message="Manual review trigger contains an unindexed query path. Consider optimizing standard lookup functions.",
                    code_snippet="stmt = select(Repository).where(Repository.full_name == request.repo_full_name)",
                    suggestion="Add db_index=True to full_name in Repository model.",
                    rule_id="missing-index"
                )
            ]
        }
        
        MOCK_JOBS[job_id] = {
            "job": job_data,
            "findings": [
                {
                    "id": uuid.uuid4(),
                    "file_path": "backend/app/api/v1/reviews.py",
                    "line_number": 82,
                    "severity": "medium",
                    "category": "performance",
                    "message": "Manual review trigger contains an unindexed query path. Consider optimizing standard lookup functions.",
                    "code_snippet": "stmt = select(Repository).where(Repository.full_name == request.repo_full_name)",
                    "suggestion": "Add db_index=True to full_name in Repository model.",
                    "rule_id": "missing-index"
                }
            ],
            "summary": {
                "job_id": job_id,
                "verdict": "approve",
                "summary": "## Manual Review Completed\n\nIdentified **1 Medium performance issue** regarding database queries."
            }
        }
        return ReviewJobResponse(**job_data)

    # 1. Resolve repository (or create mock for manual trigger)
    stmt = select(Repository).where(Repository.full_name == request.repo_full_name)
    res = await db.execute(stmt)
    repo = res.scalars().first()
    if not repo:
        # Create a mock repository record
        repo = Repository(
            id=uuid.uuid4(),
            name=request.repo_full_name.split("/")[-1],
            full_name=request.repo_full_name,
            provider="github",
            remote_id=str(uuid.uuid4().int)[:12],
            owner_id=user.id
        )
        db.add(repo)
        await db.flush()

    # 2. Resolve pull request (or create mock)
    stmt = select(PullRequest).where(
        PullRequest.repository_id == repo.id,
        PullRequest.number == request.pr_number
    )
    res = await db.execute(stmt)
    pr = res.scalars().first()
    if not pr:
        pr = PullRequest(
            id=uuid.uuid4(),
            repository_id=repo.id,
            number=request.pr_number,
            title=f"Manual Trigger PR #{request.pr_number}",
            status="open",
            source_branch="feature",
            target_branch="main",
            author_username=user.email.split("@")[0]
        )
        db.add(pr)
        await db.flush()

    # 3. Create Review Job
    commit_sha = request.commit_sha or "0000000000000000000000000000000000000000"
    review_job = ReviewJob(
        id=uuid.uuid4(),
        pull_request_id=pr.id,
        status="pending",
        trigger_type="manual",
        commit_sha=commit_sha
    )
    db.add(review_job)
    await db.commit()
    await db.refresh(review_job)

    # 4. Dispatch Celery task in background (imported dynamically to avoid circular import loops)
    try:
        from app.tasks.celery_worker import run_code_review_task
        task = run_code_review_task.delay(str(review_job.id))
        review_job.celery_task_id = str(task.id) if task and hasattr(task, "id") else None
        await db.commit()
    except Exception as e:
        # If celery broker is offline in dev/test, just log it. Test mocks will intercept this.
        import logging
        logging.getLogger(__name__).warning(f"Could not dispatch Celery task: {e}")

    return ReviewJobResponse.model_validate(review_job)


@router.get("s", response_model=PaginatedReviewsResponse)
async def list_reviews(
    page: int = 1,
    size: int = 20,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Lists all recent review jobs.
    """
    if db is None:
        populate_mock_jobs()
        mock_list = [ReviewJobResponse(**data["job"]) for data in MOCK_JOBS.values()]
        start_idx = (page - 1) * size
        end_idx = start_idx + size
        paginated_items = mock_list[start_idx:end_idx]
        return PaginatedReviewsResponse(
            items=paginated_items,
            total=len(mock_list),
            page=page,
            size=size
        )

    from sqlalchemy import func
    total_res = await db.execute(select(func.count(ReviewJob.id)))
    total = total_res.scalar() or 0

    offset = (page - 1) * size
    stmt = select(ReviewJob).order_by(ReviewJob.created_at.desc()).offset(offset).limit(size)
    res = await db.execute(stmt)
    jobs = res.scalars().all()
    
    responses = [ReviewJobResponse.model_validate(job) for job in jobs]

    return PaginatedReviewsResponse(
        items=responses,
        total=total,
        page=page,
        size=size
    )


@router.get("/{job_id}", response_model=ReviewJobResponse)
async def get_review_status(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Returns the status details of a specific review job.
    """
    if db is None:
        populate_mock_jobs()
        if job_id not in MOCK_JOBS:
            raise HTTPException(status_code=404, detail="Review job not found")
        return ReviewJobResponse(**MOCK_JOBS[job_id]["job"])

    stmt = select(ReviewJob).where(ReviewJob.id == job_id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Review job not found")
        
    return ReviewJobResponse.model_validate(job)


@router.get("/{job_id}/report", response_model=List[FindingResponse])
async def get_review_report(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Retrieves the list of findings generated by a completed review job.
    """
    if db is None:
        populate_mock_jobs()
        if job_id not in MOCK_JOBS:
            raise HTTPException(status_code=404, detail="Review job not found")
        return [FindingResponse(**f) for f in MOCK_JOBS[job_id]["findings"]]

    stmt = select(ReviewJob).where(ReviewJob.id == job_id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Review job not found")
        
    stmt_findings = select(Finding).where(Finding.review_job_id == job_id)
    res_findings = await db.execute(stmt_findings)
    findings = res_findings.scalars().all()
    return [FindingResponse.model_validate(f) for f in findings]


@router.get("/{job_id}/summary", response_model=SummaryResponse)
async def get_review_summary(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Retrieves the final synthesized review summary (Markdown format) and overall verdict.
    """
    if db is None:
        populate_mock_jobs()
        if job_id not in MOCK_JOBS:
            raise HTTPException(status_code=404, detail="Review job not found")
        return SummaryResponse(**MOCK_JOBS[job_id]["summary"])

    stmt = select(ReviewJob).where(ReviewJob.id == job_id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Review job not found")
        
    summary_text = job.summary or "Summary not available yet or job failed."
    verdict = job.verdict or "comment"
    
    return {
        "job_id": job.id,
        "verdict": verdict,
        "summary": summary_text
    }
