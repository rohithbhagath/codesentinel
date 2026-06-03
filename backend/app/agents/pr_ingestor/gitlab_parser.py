"""
GitLab MR Parser

Fetches complete Merge Request context from GitLab using python-gitlab.
Normalises the data into the shared PRContext model.

Data collected:
  - MR metadata (title, description, state, branches, author)
  - Commits
  - File changes and unified diffs (via MR.changes())
  - Discussions and notes (inline and general comments)
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import gitlab
import gitlab.exceptions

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

_FILE_STATUS_MAP: Dict[str, FileStatus] = {
    "added": FileStatus.ADDED,
    "deleted": FileStatus.REMOVED,
    "modified": FileStatus.MODIFIED,
    "renamed": FileStatus.RENAMED,
}


def _parse_dt(s: Optional[str]) -> Optional[datetime]:
    """Parse ISO 8601 string from GitLab to datetime."""
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        # Normalise to UTC
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _infer_status(change: Dict[str, Any]) -> FileStatus:
    """Infer file status from GitLab change dict flags."""
    if change.get("new_file"):
        return FileStatus.ADDED
    if change.get("deleted_file"):
        return FileStatus.REMOVED
    if change.get("renamed_file"):
        return FileStatus.RENAMED
    return FileStatus.MODIFIED


class GitLabMRParser:
    """
    Fetches and assembles a PRContext for a GitLab Merge Request.

    Uses python-gitlab synchronously under the hood (network I/O is
    wrapped in asyncio.to_thread in the agent entry point).

    Usage:
        parser = GitLabMRParser(url="https://gitlab.com", token="glpat-...")
        ctx = parser.parse("group/project", mr_iid=7)
    """

    def __init__(self, url: str, token: str) -> None:
        self._gl = gitlab.Gitlab(url=url, private_token=token)

    def parse(self, repo_full_name: str, mr_iid: int) -> PRContext:
        """
        Fetch all MR data and return a fully populated PRContext.

        Args:
            repo_full_name: e.g. "mygroup/myproject"
            mr_iid: Merge Request internal ID (iid)

        Returns:
            PRContext assembled from GitLab API responses.
        """
        logger.info(f"[GitLab] Fetching MR !{mr_iid} from {repo_full_name}")

        project = self._gl.projects.get(repo_full_name, retry_transient_errors=True)
        mr = project.mergerequests.get(mr_iid)

        # ── 1. Commits ───────────────────────────────────────────────────────
        logger.info(f"[GitLab] Fetching commits for MR !{mr_iid}")
        commits = self._parse_commits(mr.commits())

        # ── 2. File diffs ────────────────────────────────────────────────────
        logger.info(f"[GitLab] Fetching diffs for MR !{mr_iid}")
        changes_data = mr.changes()
        changed_files = self._parse_changes(changes_data.get("changes", []))

        # Aggregate totals
        total_additions = sum(f.additions for f in changed_files)
        total_deletions = sum(f.deletions for f in changed_files)

        # ── 3. Discussions (comments) ────────────────────────────────────────
        logger.info(f"[GitLab] Fetching discussions for MR !{mr_iid}")
        discussions = mr.discussions.list(all=True)
        all_comments = self._parse_discussions(discussions)

        # ── 4. Build state ───────────────────────────────────────────────────
        state_map = {"opened": "open", "closed": "closed", "merged": "merged", "locked": "closed"}
        state = state_map.get(mr.state, mr.state)

        # Extract head SHA from the last commit or diff_refs
        diff_refs = getattr(mr, "diff_refs", None) or {}
        head_sha: str = diff_refs.get("head_sha", "")
        base_sha: Optional[str] = diff_refs.get("base_sha")
        if not head_sha and commits:
            head_sha = commits[0].sha

        author = mr.author or {}

        return PRContext(
            provider=Provider.GITLAB,
            repo_full_name=repo_full_name,
            number=mr_iid,
            title=mr.title,
            description=getattr(mr, "description", None),
            url=getattr(mr, "web_url", None),
            state=state,
            is_draft=getattr(mr, "draft", False) or getattr(mr, "work_in_progress", False),
            source_branch=mr.source_branch,
            target_branch=mr.target_branch,
            author_username=author.get("username"),
            author_name=author.get("name"),
            created_at=_parse_dt(getattr(mr, "created_at", None)),
            updated_at=_parse_dt(getattr(mr, "updated_at", None)),
            merged_at=_parse_dt(getattr(mr, "merged_at", None)),
            head_sha=head_sha,
            base_sha=base_sha,
            changed_files=changed_files,
            total_additions=total_additions,
            total_deletions=total_deletions,
            total_changed_files=len(changed_files),
            commits=commits,
            comments=all_comments,
            raw_metadata={
                "id": getattr(mr, "id", None),
                "iid": mr_iid,
                "labels": getattr(mr, "labels", []),
                "milestone": getattr(mr, "milestone", None),
                "user_notes_count": getattr(mr, "user_notes_count", 0),
                "project_id": project.id,
                "sha": getattr(mr, "sha", None),
                "merge_status": getattr(mr, "merge_status", None),
            },
        )

    # ── Private parse helpers ──────────────────────────────────────────────

    @staticmethod
    def _parse_commits(commits_iter) -> List[CommitInfo]:
        commits: List[CommitInfo] = []
        for c in commits_iter:
            ca = c.committed_date if hasattr(c, "committed_date") else None
            commits.append(
                CommitInfo(
                    sha=c.id,
                    message=c.message,
                    author_name=getattr(c, "author_name", None),
                    author_email=getattr(c, "author_email", None),
                    timestamp=_parse_dt(ca),
                )
            )
        return commits

    @staticmethod
    def _parse_changes(changes: List[Dict]) -> List[FileChange]:
        files: List[FileChange] = []
        for change in changes:
            filename: str = change.get("new_path") or change.get("old_path", "")
            previous_filename: Optional[str] = (
                change.get("old_path") if change.get("renamed_file") else None
            )
            diff_text: Optional[str] = change.get("diff")
            status = _infer_status(change)
            language = detect_language_from_patch(filename, diff_text)
            hunks = parse_file_patch(diff_text, filename)

            # Count additions/deletions from parsed hunks
            additions = sum(len(h.added_lines) for h in hunks)
            deletions = sum(len(h.removed_lines) for h in hunks)

            files.append(
                FileChange(
                    filename=filename,
                    previous_filename=previous_filename,
                    status=status,
                    additions=additions,
                    deletions=deletions,
                    patch=diff_text,
                    hunks=hunks,
                    language=language,
                    is_binary=change.get("b_mode") in ("0", None) and not diff_text,
                )
            )
        return files

    @staticmethod
    def _parse_discussions(discussions) -> List[CommentInfo]:
        comments: List[CommentInfo] = []
        for discussion in discussions:
            notes = discussion.attributes.get("notes", [])
            for note in notes:
                if note.get("system"):
                    # Skip system events (e.g. "added 2 commits")
                    continue

                position = note.get("position") or {}
                file_path: Optional[str] = position.get("new_path") or position.get("old_path")
                line: Optional[int] = position.get("new_line") or position.get("old_line")
                is_inline = bool(file_path and line)

                author = note.get("author") or {}
                comments.append(
                    CommentInfo(
                        id=str(note["id"]),
                        body=note.get("body", ""),
                        author=author.get("username"),
                        file_path=file_path,
                        line=line,
                        is_inline=is_inline,
                        created_at=_parse_dt(note.get("created_at")),
                        updated_at=_parse_dt(note.get("updated_at")),
                    )
                )
        return comments
