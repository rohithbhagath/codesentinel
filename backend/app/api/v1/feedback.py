"""
Feedback Router

Handles creating and saving user feedback on code review findings.
"""

import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.db.models.user import User
from app.db.models.finding import Finding
from app.db.models.feedback import Feedback
from app.api.deps import get_current_user, require_role

router = APIRouter(prefix="/feedback", tags=["feedback"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class FeedbackRequest(BaseModel):
    finding_id: uuid.UUID = Field(..., description="The ID of the finding being rated.")
    rating: Optional[int] = Field(None, ge=1, le=5, description="Quality rating from 1 to 5.")
    comment: Optional[str] = Field(None, description="Detailed text feedback.")
    is_useful: Optional[bool] = Field(None, description="True for thumbs up, False for thumbs down.")


class FeedbackResponse(BaseModel):
    id: uuid.UUID
    finding_id: uuid.UUID
    user_id: uuid.UUID
    rating: Optional[int] = None
    comment: Optional[str] = None
    is_useful: Optional[bool] = None

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    request: FeedbackRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Submits user feedback (rating, comment, usefulness) on a specific finding.
    """
    if db is None:
        return FeedbackResponse(
            id=uuid.uuid4(),
            finding_id=request.finding_id,
            user_id=user.id,
            rating=request.rating,
            comment=request.comment,
            is_useful=request.is_useful
        )

    # 1. Verify finding exists
    stmt = select(Finding).where(Finding.id == request.finding_id)
    result = await db.execute(stmt)
    finding = result.scalars().first()
    
    if not finding:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Finding not found"
        )
        
    # 2. Check if feedback by this user for this finding already exists, update or create
    stmt_feedback = select(Feedback).where(
        Feedback.finding_id == request.finding_id,
        Feedback.user_id == user.id
    )
    result_feedback = await db.execute(stmt_feedback)
    feedback = result_feedback.scalars().first()
    
    if feedback:
        if request.rating is not None:
            feedback.rating = request.rating
        if request.comment is not None:
            feedback.comment = request.comment
        if request.is_useful is not None:
            feedback.is_useful = request.is_useful
    else:
        feedback = Feedback(
            id=uuid.uuid4(),
            finding_id=request.finding_id,
            user_id=user.id,
            rating=request.rating,
            comment=request.comment,
            is_useful=request.is_useful
        )
        db.add(feedback)
        
    await db.commit()
    await db.refresh(feedback)
    return FeedbackResponse.model_validate(feedback)
