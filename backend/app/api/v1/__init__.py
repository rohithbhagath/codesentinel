"""
API V1 Router Consolidated Mount

Combines routers for authentication, reviews, repositories, feedback, and stats.
"""

from fastapi import APIRouter
from app.api.v1.auth import router as auth_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.repos import router as repos_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.stats import router as stats_router

router = APIRouter(prefix="/api/v1")
router.include_router(auth_router)
router.include_router(reviews_router)
router.include_router(repos_router)
router.include_router(feedback_router)
router.include_router(stats_router)
