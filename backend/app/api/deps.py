"""
FastAPI Dependencies

Defines security, authentication, RBAC authorization, and rate limiting dependencies.
"""

import os
import jwt
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.db.session import get_db
from app.db.models.user import User
from app.api.rate_limiter import RedisRateLimiter

# Security config
SECRET_KEY = os.getenv("SECRET_KEY", "codesentinel_jwt_secret_key_change_me_in_prod")
ALGORITHM = "HS256"

security = HTTPBearer(auto_error=False)
rate_limiter = RedisRateLimiter()

async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    Extracts and validates the JWT access token from the Authorization header.
    Returns the database User object.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization token",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing subject",
            )
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
        
    if db is None:
        import uuid
        role = payload.get("role", "admin")
        return User(
            id=uuid.uuid4(),
            email=email,
            full_name=email.split("@")[0].capitalize(),
            role=role,
            is_active=True
        )
        
    stmt = select(User).where(User.email == email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
        
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user",
        )
        
    return user


class RoleChecker:
    """
    Dependency to enforce Role-Based Access Control (RBAC).
    """
    def __init__(self, allowed_roles: List[str]) -> None:
        self.allowed_roles = allowed_roles

    def __call__(self, user: User = Depends(get_current_user)) -> User:
        user_role = getattr(user, "role", "developer")
        if user_role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Operation not permitted. Required roles: {self.allowed_roles}, got: {user_role}"
            )
        return user


def require_role(allowed_roles: List[str]) -> RoleChecker:
    """
    Convenience wrapper for RoleChecker.
    """
    return RoleChecker(allowed_roles)


class RequestRateLimiter:
    """
    FastAPI dependency applying rate limits.
    """
    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds

    async def __call__(self, request: Request) -> None:
        # Rate limit identifier: Client IP or user email if authenticated
        identifier = "anonymous"
        
        # Check authorization header to extract user if possible
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            try:
                token = auth_header.split(" ")[1]
                payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
                identifier = payload.get("sub", "anonymous")
            except Exception:
                pass
                
        if identifier == "anonymous" and request.client:
            identifier = request.client.host
            
        key = f"rate_limit:{request.url.path}:{identifier}"
        is_limited = await rate_limiter.is_rate_limited(key, self.limit, self.window_seconds)
        
        if is_limited:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Try again later."
            )


def check_rate_limit(limit: int = 60, window_seconds: int = 60) -> RequestRateLimiter:
    """
    Applies a rate limit constraint.
    """
    return RequestRateLimiter(limit, window_seconds)
