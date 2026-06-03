import os
import logging
from fastapi import APIRouter, Request, Header, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import Dict, Any

from app.db.session import get_db
from app.db.models.user import User
from app.db.models.repository import Repository
from app.db.models.pull_request import PullRequest
from app.db.models.review_job import ReviewJob

router = APIRouter(prefix="/gitlab", tags=["gitlab-webhooks"])
logger = logging.getLogger("gitlab-webhooks")

@router.post("/webhooks")
async def gitlab_webhook(
    request: Request,
    x_gitlab_token: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    # Verify token
    secret = os.getenv("GITLAB_WEBHOOK_SECRET")
    if secret:
        if not x_gitlab_token or x_gitlab_token != secret:
            logger.warning("Invalid GitLab webhook token received")
            raise HTTPException(status_code=401, detail="Invalid GitLab webhook token")
            
    event_data = await request.json()
    object_kind = event_data.get("object_kind")
    
    # GitLab Merge Request webhook events have object_kind == 'merge_request'
    logger.info(f"Received GitLab webhook: event={object_kind}")
    
    if object_kind == "merge_request":
        attrs = event_data.get("object_attributes", {})
        action = attrs.get("action")
        
        # We trigger code review when MR is opened, updated, or reopened
        if action in ["open", "update", "reopen"]:
            await handle_merge_request(event_data, db)
            return {"status": "processing", "message": "MR review job queued"}
            
    return {"status": "ignored", "message": f"Object kind {object_kind} not processed"}

async def handle_merge_request(payload: Dict[str, Any], db: AsyncSession):
    """
    Handles GitLab merge_request events. Creates database models and dispatches the review job.
    """
    project_data = payload["project"]
    attrs = payload["object_attributes"]
    user_data = payload["user"]
    
    # 1. Resolve or create user
    user_email = user_data.get("email") or f"{user_data['username']}@gitlab.com"
    stmt = select(User).where(User.email == user_email)
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user:
        user = User(email=user_email, full_name=user_data.get("name", user_data["username"]))
        db.add(user)
        await db.flush()

    # 2. Resolve or create Repository
    repo_full_name = project_data["path_with_namespace"]
    stmt = select(Repository).where(Repository.full_name == repo_full_name)
    res = await db.execute(stmt)
    repo = res.scalars().first()
    if not repo:
        repo = Repository(
            name=project_data["name"],
            full_name=repo_full_name,
            provider="gitlab",
            remote_id=str(project_data["id"]),
            owner_id=user.id
        )
        db.add(repo)
        await db.flush()

    # 3. Resolve or create Pull Request (mapped to Merge Request in our DB)
    mr_iid = attrs["iid"]
    stmt = select(PullRequest).where(
        PullRequest.repository_id == repo.id,
        PullRequest.number == mr_iid
    )
    res = await db.execute(stmt)
    pr = res.scalars().first()
    if not pr:
        pr = PullRequest(
            repository_id=repo.id,
            number=mr_iid,
            title=attrs["title"],
            status="open",
            source_branch=attrs["source_branch"],
            target_branch=attrs["target_branch"],
            author_username=user_data["username"]
        )
        db.add(pr)
        await db.flush()
    else:
        pr.title = attrs["title"]
        pr.status = "open"
        pr.source_branch = attrs["source_branch"]
        pr.target_branch = attrs["target_branch"]

    # 4. Create Review Job
    head_sha = attrs["last_commit"]["id"]
    review_job = ReviewJob(
        pull_request_id=pr.id,
        status="pending",
        trigger_type="webhook",
        commit_sha=head_sha
    )
    db.add(review_job)
    await db.commit()
    
    logger.info(f"Created review job {review_job.id} for GitLab MR !{mr_iid} in {repo_full_name}")
    # 5. Dispatch background worker task (Celery)
    try:
        from app.tasks.celery_worker import run_code_review_task
        run_code_review_task.delay(str(review_job.id))
        logger.info(f"Dispatched Celery background task for GitLab review job {review_job.id}")
    except Exception as e:
        logger.warning(f"Could not dispatch Celery background task: {e}")
