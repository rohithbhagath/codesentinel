from app.integrations.gitlab.client import GitLabClient
from app.integrations.gitlab.webhooks import router as gitlab_router

__all__ = ["GitLabClient", "gitlab_router"]
