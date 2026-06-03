"""
Celery Background Tasks Worker

Initializes Celery and wraps the asynchronous review workflow orchestration.
"""

import os
import asyncio
import uuid
from typing import Optional
from celery import Celery

from app.db.session import async_session
from app.agents.orchestrator import WorkflowOrchestrator

# Configure broker and backend urls
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = os.getenv("REDIS_PORT", "6379")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", f"redis://{REDIS_HOST}:{REDIS_PORT}/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", f"redis://{REDIS_HOST}:{REDIS_PORT}/2")

celery_app = Celery(
    "codesentinel_tasks",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)


async def async_run_review(review_job_id_str: str, installation_id: Optional[int] = None) -> None:
    """
    Resolves the async session and executes the review workflow orchestrator.
    """
    review_job_id = uuid.UUID(review_job_id_str)
    async with async_session() as session:
        orchestrator = WorkflowOrchestrator(session)
        await orchestrator.execute_review(review_job_id, installation_id)


@celery_app.task(name="app.tasks.celery_worker.run_code_review_task")
def run_code_review_task(review_job_id_str: str, installation_id: Optional[int] = None) -> None:
    """
    Celery background task initiating the review.
    """
    asyncio.run(async_run_review(review_job_id_str, installation_id))
