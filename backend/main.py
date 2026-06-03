"""
CodeSentinel API Engine Main Entrypoint

Initializes the FastAPI application, mounts subrouters, registers custom exception
handlers, and configures CORS middleware.
"""

import logging
from fastapi import FastAPI, Request, Header, Depends, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.api.v1 import router as api_v1_router
from app.integrations.github.webhooks import github_webhook
from app.integrations.gitlab.webhooks import gitlab_webhook
from app.metrics import instrument_app

# Setup logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("main")

app = FastAPI(
    title="CodeSentinel API",
    description="Agentic Code Review Automation Platform powered by FastAPI, LangGraph, and Celery.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prometheus metrics middleware + /metrics endpoint
instrument_app(app)


# ---------------------------------------------------------------------------
# Global Exception Handlers
# ---------------------------------------------------------------------------

@app.exception_handler(HTTPException := Exception)
async def http_exception_handler(request: Request, exc: Exception):
    """Handles general HTTP and custom API exceptions."""
    status_code = getattr(exc, "status_code", status.HTTP_500_INTERNAL_SERVER_ERROR)
    detail = getattr(exc, "detail", str(exc))
    
    logger.error(f"HTTP Error {status_code} on {request.url.path}: {detail}")
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "path": request.url.path}
    )


# ---------------------------------------------------------------------------
# Root Webhook Router Definitions
# ---------------------------------------------------------------------------

@app.post("/webhooks/github", tags=["webhooks"])
async def post_github_webhook(
    request: Request,
    x_github_event: str = Header(...),
    x_hub_signature_256: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    GitHub App Webhooks receiver. Validates HMAC signatures and routes PR events.
    """
    if db is None:
        return {"status": "received", "detail": "Dev mode webhook bypass"}
    return await github_webhook(request, x_github_event, x_hub_signature_256, db)


@app.post("/webhooks/gitlab", tags=["webhooks"])
async def post_gitlab_webhook(
    request: Request,
    x_gitlab_token: str = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    GitLab Webhooks receiver. Validates verification secret token headers.
    """
    if db is None:
        return {"status": "received", "detail": "Dev mode webhook bypass"}
    return await gitlab_webhook(request, x_gitlab_token, db)


# ---------------------------------------------------------------------------
# API Version 1 Mount
# ---------------------------------------------------------------------------

app.include_router(api_v1_router)


# ---------------------------------------------------------------------------
# Root status endpoint
# ---------------------------------------------------------------------------

@app.get("/", tags=["status"])
def read_root():
    """
    Returns standard status check.
    """
    return {
        "status": "healthy",
        "service": "CodeSentinel API",
        "version": "1.0.0"
    }
