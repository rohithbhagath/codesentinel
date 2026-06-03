"""
PRIngestorAgent

Orchestrator entry point for fetching and assembling PR/MR context.
Routes to the appropriate provider parser (GitHub or GitLab) based
on the `provider` field, returning a normalised PRContext model.

Can be used:
  - Standalone: `await PRIngestorAgent().ingest(...)`
  - As a LangGraph node: call `agent.as_node()` to get a node function
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Dict, Optional

from app.agents.pr_ingestor.github_parser import GitHubPRParser
from app.agents.pr_ingestor.gitlab_parser import GitLabMRParser
from app.agents.pr_ingestor.models import PRContext, Provider
from app.integrations.github.client import GitHubAppClient

logger = logging.getLogger(__name__)


class PRIngestorAgent:
    """
    Fetches complete PR/MR context from GitHub or GitLab and returns a PRContext.

    GitHub path:
      - Uses GitHubAppClient to obtain an installation access token via JWT auth
      - Then passes the token to GitHubPRParser for API calls

    GitLab path:
      - Uses GitLabMRParser with the configured personal access token
      - Parser runs in a thread pool (it uses synchronous python-gitlab)
    """

    def __init__(
        self,
        github_client: Optional[GitHubAppClient] = None,
        gitlab_token: Optional[str] = None,
        gitlab_url: Optional[str] = None,
    ) -> None:
        self._github_client = github_client or GitHubAppClient()
        self._gitlab_token = gitlab_token or os.getenv("GITLAB_PERSONAL_ACCESS_TOKEN", "")
        self._gitlab_url = gitlab_url or os.getenv("GITLAB_URL", "https://gitlab.com")

    # ── Public API ────────────────────────────────────────────────────────

    async def ingest(
        self,
        provider: str,
        repo_full_name: str,
        number: int,
        installation_id: Optional[int] = None,
    ) -> PRContext:
        """
        Ingest a pull request or merge request and return a PRContext.

        Args:
            provider:         "github" or "gitlab"
            repo_full_name:   e.g. "owner/repo" or "group/project"
            number:           PR number (GitHub) or MR iid (GitLab)
            installation_id:  GitHub App installation ID (required for GitHub)

        Returns:
            Populated PRContext ready for downstream agents.

        Raises:
            ValueError: if provider is unsupported or credentials are missing
            httpx.HTTPError / gitlab.exceptions.GitlabError: on API failures
        """
        provider_enum = Provider(provider.lower())

        if provider_enum == Provider.GITHUB:
            return await self._ingest_github(repo_full_name, number, installation_id)

        if provider_enum == Provider.GITLAB:
            return await self._ingest_gitlab(repo_full_name, number)

        raise ValueError(f"Unsupported provider: {provider!r}. Expected 'github' or 'gitlab'.")

    # ── LangGraph node adapter ────────────────────────────────────────────

    def as_node(self):
        """
        Return a LangGraph-compatible async node function.

        The state dict is expected to contain:
          - provider (str)
          - repo_full_name (str)
          - number (int)
          - installation_id (int, optional, GitHub only)

        On success, injects `pr_context` (PRContext) into the state.
        """

        async def _node(state: Dict[str, Any]) -> Dict[str, Any]:
            ctx = await self.ingest(
                provider=state["provider"],
                repo_full_name=state["repo_full_name"],
                number=state["number"],
                installation_id=state.get("installation_id"),
            )
            return {**state, "pr_context": ctx}

        return _node

    # ── Private helpers ───────────────────────────────────────────────────

    async def _ingest_github(
        self,
        repo_full_name: str,
        pr_number: int,
        installation_id: Optional[int],
    ) -> PRContext:
        if not installation_id:
            raise ValueError(
                "installation_id is required to ingest a GitHub PR via the GitHub App."
            )

        logger.info(f"[PRIngestor] GitHub: {repo_full_name} PR#{pr_number} (install={installation_id})")

        # Exchange App JWT for an installation access token
        token = await self._github_client.get_installation_access_token(installation_id)
        parser = GitHubPRParser(token=token)
        return await parser.parse(repo_full_name, pr_number)

    async def _ingest_gitlab(self, repo_full_name: str, mr_iid: int) -> PRContext:
        if not self._gitlab_token:
            raise ValueError(
                "GITLAB_PERSONAL_ACCESS_TOKEN env var (or gitlab_token arg) is required."
            )

        logger.info(f"[PRIngestor] GitLab: {repo_full_name} MR!{mr_iid}")

        # python-gitlab is synchronous; run in a thread to avoid blocking the event loop
        parser = GitLabMRParser(url=self._gitlab_url, token=self._gitlab_token)
        return await asyncio.to_thread(parser.parse, repo_full_name, mr_iid)
