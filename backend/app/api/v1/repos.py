"""
Repositories Router

Handles listing repositories and editing repository status/configuration.
"""

import uuid
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.db.models.user import User
from app.db.models.repository import Repository
from app.api.deps import get_current_user, require_role

router = APIRouter(prefix="/repo", tags=["repositories"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class RepoResponse(BaseModel):
    id: uuid.UUID
    name: str
    full_name: str
    provider: str
    remote_id: str
    owner_id: uuid.UUID
    is_active: bool
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UpdateRepoRequest(BaseModel):
    name: Optional[str] = Field(None, description="The repository name.")
    full_name: Optional[str] = Field(None, description="The repository full name (e.g. 'owner/repo').")
    is_active: Optional[bool] = Field(None, description="Set whether CodeSentinel reviews are enabled for this repository.")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("s", response_model=List[RepoResponse])
async def list_repositories(
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer", "viewer"]))
):
    """
    Returns the list of all repositories synced with CodeSentinel.
    """
    if db is None:
        return [
            RepoResponse(
                id=uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"),
                name="service-orchestrator",
                full_name="acme/service-orchestrator",
                provider="github",
                remote_id="12345678",
                owner_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
                is_active=True,
                created_at=datetime.now() - timedelta(days=30)
            ),
            RepoResponse(
                id=uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"),
                name="data-pipeline",
                full_name="acme/data-pipeline",
                provider="github",
                remote_id="87654321",
                owner_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
                is_active=True,
                created_at=datetime.now() - timedelta(days=20)
            ),
            RepoResponse(
                id=uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc"),
                name="react-dashboard",
                full_name="acme/react-dashboard",
                provider="gitlab",
                remote_id="99887766",
                owner_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
                is_active=False,
                created_at=datetime.now() - timedelta(days=10)
            )
        ]

    stmt = select(Repository).order_by(Repository.full_name.asc())
    result = await db.execute(stmt)
    repos = result.scalars().all()
    return [RepoResponse.model_validate(r) for r in repos]


@router.put("s/{repo_id}", response_model=RepoResponse)
async def update_repository(
    repo_id: uuid.UUID,
    request: UpdateRepoRequest,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(require_role(["admin", "developer"]))
):
    """
    Updates configuration for a specific repository (e.g., active state).
    Requires 'admin' or 'developer' role.
    """
    if db is None:
        return RepoResponse(
            id=repo_id,
            name=request.name or "updated-repo",
            full_name=request.full_name or "acme/updated-repo",
            provider="github",
            remote_id="12345678",
            owner_id=uuid.UUID("00000000-0000-0000-0000-000000000000"),
            is_active=request.is_active if request.is_active is not None else True,
            created_at=datetime.now()
        )

    stmt = select(Repository).where(Repository.id == repo_id)
    result = await db.execute(stmt)
    repo = result.scalars().first()
    
    if not repo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found"
        )
        
    # Apply updates
    if request.name is not None:
        repo.name = request.name
    if request.full_name is not None:
        repo.full_name = request.full_name
    if request.is_active is not None:
        repo.is_active = request.is_active
        
    await db.commit()
    await db.refresh(repo)
    return RepoResponse.model_validate(repo)
