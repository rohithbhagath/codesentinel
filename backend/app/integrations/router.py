from fastapi import APIRouter
from app.integrations.github.webhooks import router as github_router
from app.integrations.gitlab.webhooks import router as gitlab_router

router = APIRouter(prefix="/integrations")
router.include_router(github_router)
router.include_router(gitlab_router)
