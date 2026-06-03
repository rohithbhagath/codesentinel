"""
PRIngestor Agent Models

Defines all data structures used by the PR Ingestor agent:
- DiffLine: a single line within a hunk
- DiffHunk: a parsed hunk with classified lines and language
- FileChange: file-level diff with all hunks
- CommitInfo: per-commit metadata
- CommentInfo: a review comment or discussion thread
- PRContext: top-level aggregate model for a full PR/MR context
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict, Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class LineType(str, Enum):
    ADDED = "added"
    REMOVED = "removed"
    CONTEXT = "context"


class FileStatus(str, Enum):
    ADDED = "added"
    REMOVED = "removed"
    MODIFIED = "modified"
    RENAMED = "renamed"
    COPIED = "copied"
    UNCHANGED = "unchanged"


class Provider(str, Enum):
    GITHUB = "github"
    GITLAB = "gitlab"


# ---------------------------------------------------------------------------
# DiffLine — single line within a hunk
# ---------------------------------------------------------------------------

class DiffLine(BaseModel):
    """A single line in a diff hunk."""
    line_type: LineType
    content: str = Field(description="Raw line content without leading +/-/ prefix")
    new_line_no: Optional[int] = Field(None, description="Line number in the new file (None for removed lines)")
    old_line_no: Optional[int] = Field(None, description="Line number in the old file (None for added lines)")


# ---------------------------------------------------------------------------
# DiffHunk — parsed hunk
# ---------------------------------------------------------------------------

class DiffHunk(BaseModel):
    """
    A structured representation of a single diff hunk.
    
    Each hunk starts with a @@ header and contains a sequence of
    added, removed, and context lines, plus tree-sitter language detection.
    """
    file: str = Field(description="File path this hunk belongs to")
    hunk_header: str = Field(description="Raw @@ header line, e.g. '@@ -10,8 +10,12 @@'")
    old_start: int = Field(description="Starting line number in the old file")
    old_count: int = Field(description="Number of lines in old file covered by this hunk")
    new_start: int = Field(description="Starting line number in the new file")
    new_count: int = Field(description="Number of lines in new file covered by this hunk")
    added_lines: List[DiffLine] = Field(default_factory=list, description="Lines added in this hunk")
    removed_lines: List[DiffLine] = Field(default_factory=list, description="Lines removed in this hunk")
    context_lines: List[DiffLine] = Field(default_factory=list, description="Unchanged context lines")
    all_lines: List[DiffLine] = Field(default_factory=list, description="All lines in order (preserves diff sequence)")
    language: Optional[str] = Field(None, description="Detected programming language via tree-sitter mapping")
    raw_diff: str = Field(default="", description="Raw unified diff text for this hunk")

    @property
    def net_change(self) -> int:
        """Net lines changed (added - removed)."""
        return len(self.added_lines) - len(self.removed_lines)


# ---------------------------------------------------------------------------
# FileChange — file-level diff aggregation
# ---------------------------------------------------------------------------

class FileChange(BaseModel):
    """
    Represents all diff hunks for a single changed file in a PR/MR.
    """
    filename: str = Field(description="Path of the file in the new version")
    previous_filename: Optional[str] = Field(None, description="Previous path (for renames/copies)")
    status: FileStatus = Field(description="Nature of the file change")
    additions: int = Field(0, description="Total lines added in this file")
    deletions: int = Field(0, description="Total lines removed in this file")
    patch: Optional[str] = Field(None, description="Raw unified diff patch for the whole file")
    hunks: List[DiffHunk] = Field(default_factory=list, description="Parsed diff hunks")
    language: Optional[str] = Field(None, description="Detected language (from filename)")
    is_binary: bool = Field(False, description="True if this is a binary file")


# ---------------------------------------------------------------------------
# CommitInfo — per-commit metadata
# ---------------------------------------------------------------------------

class CommitInfo(BaseModel):
    """Metadata for a single commit in a PR/MR."""
    sha: str
    message: str
    author_name: Optional[str] = None
    author_email: Optional[str] = None
    author_username: Optional[str] = None
    timestamp: Optional[datetime] = None
    url: Optional[str] = None


# ---------------------------------------------------------------------------
# CommentInfo — review comment / discussion
# ---------------------------------------------------------------------------

class CommentInfo(BaseModel):
    """
    A single review comment or discussion note on a PR/MR.
    May be general (no file/line) or inline (attached to a specific diff line).
    """
    id: str
    body: str
    author: Optional[str] = None
    file_path: Optional[str] = None
    line: Optional[int] = None
    is_inline: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    url: Optional[str] = None


# ---------------------------------------------------------------------------
# PRContext — top-level aggregate model
# ---------------------------------------------------------------------------

class PRContext(BaseModel):
    """
    Fully assembled context for a Pull Request (GitHub) or Merge Request (GitLab).
    
    This is the primary input model consumed by downstream LangGraph review agents.
    All data is normalised from provider-specific formats into a single schema.
    """
    # Identity
    provider: Provider
    repo_full_name: str = Field(description="e.g. 'owner/repo' or 'group/project'")
    number: int = Field(description="PR/MR number (iid for GitLab)")
    title: str
    description: Optional[str] = None
    url: Optional[str] = None

    # State
    state: str = Field(description="'open', 'closed', 'merged'")
    is_draft: bool = False
    source_branch: str
    target_branch: str

    # Author
    author_username: Optional[str] = None
    author_name: Optional[str] = None

    # Timestamps
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    merged_at: Optional[datetime] = None

    # Head commit
    head_sha: str = Field(description="SHA of the tip commit being reviewed")
    base_sha: Optional[str] = None

    # Diffs and files
    changed_files: List[FileChange] = Field(default_factory=list)
    total_additions: int = 0
    total_deletions: int = 0
    total_changed_files: int = 0

    # Commits
    commits: List[CommitInfo] = Field(default_factory=list)

    # Comments (all review comments and discussion threads)
    comments: List[CommentInfo] = Field(default_factory=list)

    # Extra provider-specific metadata (raw)
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def all_hunks(self) -> List[DiffHunk]:
        """Flat list of all hunks across all changed files."""
        return [hunk for f in self.changed_files for hunk in f.hunks]

    @property
    def languages(self) -> List[str]:
        """Unique set of languages detected across changed files."""
        seen = set()
        result = []
        for f in self.changed_files:
            if f.language and f.language not in seen:
                seen.add(f.language)
                result.append(f.language)
        return result
