"""
GitHub PR Parser

Fetches complete Pull Request context from the GitHub REST API using an
Installation Access Token. Assembles a normalised PRContext model.

Endpoints used:
  GET /repos/{owner}/{repo}/pulls/{pull_number}               → PR metadata
  GET /repos/{owner}/{repo}/pulls/{pull_number}/commits       → commits
  GET /repos/{owner}/{repo}/pulls/{pull_number}/files         → file diffs
  GET /repos/{owner}/{repo}/pulls/{pull_number}/comments      → review comments
  GET /repos/{owner}/{repo}/pulls/{pull_number}/reviews       → review threads
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx

from app.agents.pr_ingestor.diff_parser import parse_file_patch
from app.agents.pr_ingestor.language_detector import detect_language_from_patch
from app.agents.pr_ingestor.models import (
    CommitInfo,
    CommentInfo,
    FileChange,
    FileStatus,
    PRContext,
    Provider,
)

logger = logging.getLogger(__name__)

_GITHUB_API = "https://api.github.com"
_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

# Map GitHub file status strings → our FileStatus enum
_FILE_STATUS_MAP: Dict[str, FileStatus] = {
    "added": FileStatus.ADDED,
    "removed": FileStatus.REMOVED,
    "modified": FileStatus.MODIFIED,
    "renamed": FileStatus.RENAMED,
    "copied": FileStatus.COPIED,
    "changed": FileStatus.MODIFIED,
    "unchanged": FileStatus.UNCHANGED,
}


def _auth_headers(token: str) -> Dict[str, str]:
    return {**_HEADERS, "Authorization": f"token {token}"}


def _parse_dt(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


async def _paginate(client: httpx.AsyncClient, url: str, headers: Dict[str, str]) -> List[Dict]:
    """
    Follow GitHub pagination (Link header) and collect all items.
    """
    results: List[Dict] = []
    next_url: Optional[str] = url

    while next_url:
        resp = await client.get(next_url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            results.extend(data)
        else:
            results.append(data)

        # Parse Link header for next page
        link = resp.headers.get("Link", "")
        next_url = None
        for part in link.split(","):
            part = part.strip()
            if 'rel="next"' in part:
                next_url = part.split(";")[0].strip().strip("<>")
                break

    return results


class GitHubPRParser:
    """
    Fetches and assembles a PRContext for a GitHub Pull Request.

    Usage:
        parser = GitHubPRParser(token="ghp_...")
        ctx = await parser.parse("owner/repo", pr_number=42)
    """

    def __init__(self, token: str) -> None:
        self._token = token

    async def parse(self, repo_full_name: str, pr_number: int) -> PRContext:
        """
        Fetch all PR data and return a fully populated PRContext.

        Args:
            repo_full_name: e.g. "octocat/Hello-World"
            pr_number: Pull Request number

        Returns:
            PRContext assembled from GitHub API responses.
        """
        owner, repo = repo_full_name.split("/", 1)
        base_url = f"{_GITHUB_API}/repos/{owner}/{repo}/pulls/{pr_number}"
        headers = _auth_headers(self._token)

        async with httpx.AsyncClient(timeout=30.0) as client:
            # ── 1. PR metadata ───────────────────────────────────────────────
            logger.info(f"[GitHub] Fetching PR #{pr_number} from {repo_full_name}")
            pr_resp = await client.get(base_url, headers=headers)
            pr_resp.raise_for_status()
            pr_data: Dict[str, Any] = pr_resp.json()

            # ── 2. Commits ───────────────────────────────────────────────────
            logger.info(f"[GitHub] Fetching commits for PR #{pr_number}")
            commits_raw = await _paginate(client, f"{base_url}/commits", headers)
            commits = self._parse_commits(commits_raw)

            # ── 3. Changed files / diffs ─────────────────────────────────────
            logger.info(f"[GitHub] Fetching files for PR #{pr_number}")
            files_raw = await _paginate(client, f"{base_url}/files", headers)
            changed_files = self._parse_files(files_raw)

            # ── 4. Review comments (inline) ──────────────────────────────────
            logger.info(f"[GitHub] Fetching comments for PR #{pr_number}")
            comments_raw = await _paginate(client, f"{base_url}/comments", headers)

            # ── 5. PR-level comments (issue comments) ────────────────────────
            issue_comments_url = (
                f"{_GITHUB_API}/repos/{owner}/{repo}/issues/{pr_number}/comments"
            )
            issue_comments_raw = await _paginate(client, issue_comments_url, headers)

        all_comments = self._parse_review_comments(comments_raw) + self._parse_issue_comments(
            issue_comments_raw
        )

        return PRContext(
            provider=Provider.GITHUB,
            repo_full_name=repo_full_name,
            number=pr_number,
            title=pr_data["title"],
            description=pr_data.get("body"),
            url=pr_data.get("html_url"),
            state=pr_data.get("state", "open"),
            is_draft=pr_data.get("draft", False),
            source_branch=pr_data["head"]["ref"],
            target_branch=pr_data["base"]["ref"],
            author_username=pr_data["user"]["login"],
            created_at=_parse_dt(pr_data.get("created_at")),
            updated_at=_parse_dt(pr_data.get("updated_at")),
            merged_at=_parse_dt(pr_data.get("merged_at")),
            head_sha=pr_data["head"]["sha"],
            base_sha=pr_data["base"]["sha"],
            changed_files=changed_files,
            total_additions=pr_data.get("additions", 0),
            total_deletions=pr_data.get("deletions", 0),
            total_changed_files=pr_data.get("changed_files", len(changed_files)),
            commits=commits,
            comments=all_comments,
            raw_metadata={
                "id": pr_data.get("id"),
                "node_id": pr_data.get("node_id"),
                "labels": [lb["name"] for lb in pr_data.get("labels", [])],
                "milestone": pr_data.get("milestone"),
                "review_comments": pr_data.get("review_comments", 0),
                "comments": pr_data.get("comments", 0),
                "commits_count": pr_data.get("commits", 0),
                "mergeable": pr_data.get("mergeable"),
            },
        )

    # ── Private parse helpers ──────────────────────────────────────────────

    @staticmethod
    def _parse_commits(raw: List[Dict]) -> List[CommitInfo]:
        commits = []
        for item in raw:
            c = item.get("commit", {})
            author_data = c.get("author") or {}
            gh_author = item.get("author") or {}
            commits.append(
                CommitInfo(
                    sha=item["sha"],
                    message=c.get("message", ""),
                    author_name=author_data.get("name"),
                    author_email=author_data.get("email"),
                    author_username=gh_author.get("login"),
                    timestamp=_parse_dt(author_data.get("date")),
                    url=item.get("html_url"),
                )
            )
        return commits

    @staticmethod
    def _parse_files(raw: List[Dict]) -> List[FileChange]:
        files = []
        for item in raw:
            filename = item.get("filename", "")
            patch = item.get("patch")
            status_str = item.get("status", "modified")
            status = _FILE_STATUS_MAP.get(status_str, FileStatus.MODIFIED)
            language = detect_language_from_patch(filename, patch)
            hunks = parse_file_patch(patch, filename)

            files.append(
                FileChange(
                    filename=filename,
                    previous_filename=item.get("previous_filename"),
                    status=status,
                    additions=item.get("additions", 0),
                    deletions=item.get("deletions", 0),
                    patch=patch,
                    hunks=hunks,
                    language=language,
                    is_binary=item.get("status") == "removed" and not patch,
                )
            )
        return files

    @staticmethod
    def _parse_review_comments(raw: List[Dict]) -> List[CommentInfo]:
        comments = []
        for item in raw:
            comments.append(
                CommentInfo(
                    id=str(item["id"]),
                    body=item.get("body", ""),
                    author=item.get("user", {}).get("login"),
                    file_path=item.get("path"),
                    line=item.get("line") or item.get("original_line"),
                    is_inline=True,
                    created_at=_parse_dt(item.get("created_at")),
                    updated_at=_parse_dt(item.get("updated_at")),
                    url=item.get("html_url"),
                )
            )
        return comments

    @staticmethod
    def _parse_issue_comments(raw: List[Dict]) -> List[CommentInfo]:
        comments = []
        for item in raw:
            comments.append(
                CommentInfo(
                    id=str(item["id"]),
                    body=item.get("body", ""),
                    author=item.get("user", {}).get("login"),
                    is_inline=False,
                    created_at=_parse_dt(item.get("created_at")),
                    updated_at=_parse_dt(item.get("updated_at")),
                    url=item.get("html_url"),
                )
            )
        return comments
