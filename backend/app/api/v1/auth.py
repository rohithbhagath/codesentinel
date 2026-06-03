"""
Authentication Router

Handles user login, user registration, and JWT token issuance.
Dev mode (APP_ENV=development) issues tokens without a DB connection.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
import jwt

from app.db.session import get_db
from app.db.models.user import User
from app.api.deps import SECRET_KEY, ALGORITHM, get_current_user

router = APIRouter(prefix="/auth", tags=["authentication"])

_DEV_MODE = os.getenv("APP_ENV", "production").lower() in ("development", "dev", "test")


def _make_token(email: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=24)
    return jwt.encode({"sub": email, "role": role, "exp": expire}, SECRET_KEY, algorithm=ALGORITHM)


class TokenRequest(BaseModel):
    email: str
    password: str
    role: str = "admin"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user_email: str
    role: str


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    is_active: bool

    class Config:
        from_attributes = True


@router.post("/token", response_model=TokenResponse)
async def generate_token(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Simulates user login and returns a signed JWT.
    Supports both JSON payloads and form-urlencoded requests.
    In development mode (APP_ENV=development), works without a database connection.
    """
    content_type = request.headers.get("content-type", "")
    email = None
    password = None
    role = "admin"

    if "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        email = form.get("username") or form.get("email")
        password = form.get("password")
        role = form.get("role", "admin")
    else:
        try:
            body = await request.json()
            email = body.get("email") or body.get("username")
            password = body.get("password")
            role = body.get("role", "admin")
        except Exception:
            pass

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email/username is required",
        )
    if not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password is required",
        )

    # ── Dev-mode fast path: no DB required ──────────────────────────
    if _DEV_MODE or db is None:
        role = role if role in ("admin", "reviewer", "viewer") else "admin"
        return TokenResponse(
            access_token=_make_token(email, role),
            token_type="bearer",
            user_email=email,
            role=role,
        )

    # ── Production path: DB-backed user lookup ───────────────────────
    try:
        stmt = select(User).where(User.email == email)
        result = await db.execute(stmt)
        user = result.scalars().first()

        if not user:
            role = role if role in ("admin", "reviewer", "viewer") else "admin"
            user = User(
                email=email,
                full_name=email.split("@")[0].capitalize(),
                role=role,
                is_active=True,
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        elif role != user.role:
            user.role = role
            await db.commit()
            await db.refresh(user)

        return TokenResponse(
            access_token=_make_token(user.email, user.role),
            token_type="bearer",
            user_email=user.email,
            role=user.role,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unavailable: {exc}",
        )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Returns the current logged-in user profile.
    """
    return current_user
