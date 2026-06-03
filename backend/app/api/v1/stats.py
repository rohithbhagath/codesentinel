"""
Stats Router

Aggregates statistics and metrics across review jobs, findings, and processing durations.
"""

from typing import Dict, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.db.models.user import User
from app.db.models.review_job import ReviewJob
from app.db.models.finding import Finding
from app.api.deps import get_current_user, require_role

router = APIRouter(prefix="/stats", tags=["statistics"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class FindingsBySeverityItem(BaseModel):
    severity: str
    count: int


class FindingsByCategoryItem(BaseModel):
    category: str
    count: int


class ReviewsOverTimeItem(BaseModel):
    date: str
    count: int


class StatsResponse(BaseModel):
    total_reviews: int
    completed_reviews: int
    failed_reviews: int
    average_findings_per_review: float
    findings_by_severity: List[FindingsBySeverityItem]
    findings_by_category: List[FindingsByCategoryItem]
    reviews_over_time: List[ReviewsOverTimeItem]


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=StatsResponse)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Computes system-wide review statistics: counts of jobs, findings, averages, and cost details.
    Returns demo data when running without a database connection.
    """
    # ── Dev-mode demo response ────────────────────────────────────────
    if db is None:
        return StatsResponse(
            total_reviews=142,
            completed_reviews=128,
            failed_reviews=3,
            average_findings_per_review=4.7,
            findings_by_severity=[
                FindingsBySeverityItem(severity="critical", count=18),
                FindingsBySeverityItem(severity="high", count=47),
                FindingsBySeverityItem(severity="medium", count=98),
                FindingsBySeverityItem(severity="low", count=134),
                FindingsBySeverityItem(severity="info", count=62),
            ],
            findings_by_category=[
                FindingsByCategoryItem(category="Security", count=52),
                FindingsByCategoryItem(category="Bug", count=44),
                FindingsByCategoryItem(category="Performance", count=38),
                FindingsByCategoryItem(category="Code Quality", count=71),
                FindingsByCategoryItem(category="Tests", count=29),
                FindingsByCategoryItem(category="Architecture", count=17),
                FindingsByCategoryItem(category="Docs", count=8),
            ],
            reviews_over_time=[
                ReviewsOverTimeItem(date="May 27", count=8),
                ReviewsOverTimeItem(date="May 28", count=12),
                ReviewsOverTimeItem(date="May 29", count=9),
                ReviewsOverTimeItem(date="May 30", count=15),
                ReviewsOverTimeItem(date="May 31", count=11),
                ReviewsOverTimeItem(date="Jun 01", count=18),
                ReviewsOverTimeItem(date="Jun 02", count=14),
            ],
        )

    # ── Production: DB-backed aggregations ───────────────────────────
    # 1. Total jobs count
    res = await db.execute(select(func.count(ReviewJob.id)))
    total_jobs = res.scalar() or 0

    # 2. Count by status
    res = await db.execute(select(ReviewJob.status, func.count(ReviewJob.id)).group_by(ReviewJob.status))
    status_counts = dict(res.all())

    # 3. Total findings count
    res = await db.execute(select(func.count(Finding.id)))
    total_findings = res.scalar() or 0

    # 4. Findings by severity
    res = await db.execute(select(Finding.severity, func.count(Finding.id)).group_by(Finding.severity))
    severity_counts = dict(res.all())

    # 5. Findings by category
    res = await db.execute(select(Finding.category, func.count(Finding.id)).group_by(Finding.category))
    category_counts = dict(res.all())

    completed_reviews = status_counts.get("completed", 0)
    avg_findings = total_findings / max(completed_reviews, 1)

    severity_items = [
        FindingsBySeverityItem(severity=k, count=v) for k, v in severity_counts.items()
    ]
    category_items = [
        FindingsByCategoryItem(category=k, count=v) for k, v in category_counts.items()
    ]

    reviews_over_time = [
        ReviewsOverTimeItem(date="Active", count=total_jobs)
    ]

    return StatsResponse(
        total_reviews=total_jobs,
        completed_reviews=completed_reviews,
        failed_reviews=status_counts.get("failed", 0),
        average_findings_per_review=round(avg_findings, 1),
        findings_by_severity=severity_items,
        findings_by_category=category_items,
        reviews_over_time=reviews_over_time,
    )
