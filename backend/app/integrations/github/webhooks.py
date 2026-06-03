import hmac
import hashlib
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

router = APIRouter(prefix="/github", tags=["github-webhooks"])
logger = logging.getLogger("github-webhooks")

def verify_signature(payload: bytes, signature: str, secret: str) -> bool:
    """
    Verify GitHub webhook signature using HMAC SHA-256.
    """
    if not signature or not signature.startswith("sha256="):
        return False
    expected_signature = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature.split("=")[1], expected_signature)

@router.post("/webhooks")
async def github_webhook(
    request: Request,
    x_github_event: str = Header(...),
    x_hub_signature_256: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    # Verify signature
    secret = os.getenv("GITHUB_WEBHOOK_SECRET")
    if secret:
        payload = await request.body()
        if not x_hub_signature_256 or not verify_signature(payload, x_hub_signature_256, secret):
            logger.warning("Invalid webhook signature received")
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
    
    # Process event payload
    event_data = await request.json()
    action = event_data.get("action")
    
    logger.info(f"Received GitHub webhook: event={x_github_event}, action={action}")
    
    if x_github_event == "pull_request" and action in ["opened", "synchronize"]:
        await handle_pull_request(event_data, db)
        return {"status": "processing", "message": "PR review job queued"}
        
    return {"status": "ignored", "message": f"Event {x_github_event}:{action} not processed"}

async def handle_pull_request(payload: Dict[str, Any], db: AsyncSession):
    """
    Handles a pull_request event. Creates Repository, PullRequest, and ReviewJob records,
    and initiates the code review task.
    """
    repo_data = payload["repository"]
    pr_data = payload["pull_request"]
    sender_data = payload["sender"]
    
    # 1. Resolve or create user (owner of the review / repository)
    # For simulation, we associate or fetch a system user
    user_email = f"{sender_data['login']}@github.com"
    stmt = select(User).where(User.email == user_email)
    res = await db.execute(stmt)
    user = res.scalars().first()
    if not user:
        user = User(email=user_email, full_name=sender_data.get("name", sender_data["login"]))
        db.add(user)
        await db.flush()
        
    # 2. Resolve or create Repository
    repo_full_name = repo_data["full_name"]
    stmt = select(Repository).where(Repository.full_name == repo_full_name)
    res = await db.execute(stmt)
    repo = res.scalars().first()
    if not repo:
        repo = Repository(
            name=repo_data["name"],
            full_name=repo_full_name,
            provider="github",
            remote_id=str(repo_data["id"]),
            owner_id=user.id
        )
        db.add(repo)
        await db.flush()
        
    # 3. Resolve or create Pull Request
    pr_number = pr_data["number"]
    stmt = select(PullRequest).where(
        PullRequest.repository_id == repo.id,
        PullRequest.number == pr_number
    )
    res = await db.execute(stmt)
    pr = res.scalars().first()
    if not pr:
        pr = PullRequest(
            repository_id=repo.id,
            number=pr_number,
            title=pr_data["title"],
            status="open",
            source_branch=pr_data["head"]["ref"],
            target_branch=pr_data["base"]["ref"],
            author_username=pr_data["user"]["login"]
        )
        db.add(pr)
        await db.flush()
    else:
        # Update details if PR was reopened / synchronized
        pr.title = pr_data["title"]
        pr.status = "open"
        pr.source_branch = pr_data["head"]["ref"]
        pr.target_branch = pr_data["base"]["ref"]
        
    # 4. Create Review Job
    head_sha = pr_data["head"]["sha"]
    review_job = ReviewJob(
        pull_request_id=pr.id,
        status="pending",
        trigger_type="webhook",
        commit_sha=head_sha
    )
    db.add(review_job)
    await db.commit()
    
    logger.info(f"Created review job {review_job.id} for PR #{pr_number} in {repo_full_name}")
    
    # 5. Dispatch background worker task (Celery)
    try:
        from app.tasks.celery_worker import run_code_review_task
        run_code_review_task.delay(str(review_job.id))
        logger.info(f"Dispatched Celery background task for review job {review_job.id}")
    except Exception as e:
        logger.warning(f"Could not dispatch Celery background task: {e}")
