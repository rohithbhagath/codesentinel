"""
Diff Parser

Parses unified diff text (as returned by GitHub/GitLab APIs) into structured
DiffHunk objects. Each hunk records added, removed, and context lines separately
while also maintaining the full ordered sequence for rendering.

Supports:
- Standard unified diff @@ hunk headers
- Git extended headers (new file, deleted file, renamed)
- Line number tracking for both old and new files
- Language detection via language_detector module
"""

from __future__ import annotations

import re
from typing import List, Optional

from app.agents.pr_ingestor.models import DiffHunk, DiffLine, LineType
from app.agents.pr_ingestor.language_detector import detect_language

# Regex for @@ hunk header: @@ -old_start[,old_count] +new_start[,new_count] @@[ section]
_HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)?$"
)


def parse_unified_diff(raw_diff: str, filename: str) -> List[DiffHunk]:
    """
    Parse a unified diff string into a list of DiffHunk objects.

    Args:
        raw_diff: The raw patch/diff text (may contain multiple hunks).
        filename: The file path this diff belongs to (used for language detection).

    Returns:
        A list of DiffHunk instances, one per @@ section found in the diff.
    """
    language = detect_language(filename)
    hunks: List[DiffHunk] = []
    current_hunk: Optional[_HunkAccumulator] = None

    for line in raw_diff.splitlines(keepends=True):
        stripped = line.rstrip("\n").rstrip("\r")

        m = _HUNK_HEADER_RE.match(stripped)
        if m:
            # Flush any in-progress hunk
            if current_hunk:
                hunks.append(current_hunk.build(filename, language))

            old_start = int(m.group(1))
            old_count = int(m.group(2)) if m.group(2) is not None else 1
            new_start = int(m.group(3))
            new_count = int(m.group(4)) if m.group(4) is not None else 1

            current_hunk = _HunkAccumulator(
                hunk_header=stripped,
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
            )
            continue

        if current_hunk is None:
            # Lines before the first @@ (git diff headers, index lines, etc.) — skip
            continue

        if stripped.startswith("+") and not stripped.startswith("+++"):
            current_hunk.push_added(stripped[1:])
        elif stripped.startswith("-") and not stripped.startswith("---"):
            current_hunk.push_removed(stripped[1:])
        elif stripped.startswith(" ") or stripped == "":
            # Context line (space prefix or empty)
            current_hunk.push_context(stripped[1:] if stripped.startswith(" ") else "")
        elif stripped == r"\ No newline at end of file":
            # Git annotation — skip, no line to record
            pass
        # Other git diff headers (diff --git, index, ---/+++ file lines) are ignored

    # Flush final hunk
    if current_hunk:
        hunks.append(current_hunk.build(filename, language))

    return hunks


def parse_file_patch(patch: Optional[str], filename: str) -> List[DiffHunk]:
    """
    Convenience function: parse a nullable patch string.
    Returns empty list if patch is None or empty.
    """
    if not patch:
        return []
    return parse_unified_diff(patch, filename)


# ---------------------------------------------------------------------------
# Internal Accumulator (not exposed in public API)
# ---------------------------------------------------------------------------

class _HunkAccumulator:
    """
    Stateful accumulator that collects lines while scanning through one hunk,
    then builds an immutable DiffHunk on demand.
    """

    def __init__(
        self,
        hunk_header: str,
        old_start: int,
        old_count: int,
        new_start: int,
        new_count: int,
    ) -> None:
        self.hunk_header = hunk_header
        self.old_start = old_start
        self.old_count = old_count
        self.new_start = new_start
        self.new_count = new_count

        self._added: List[DiffLine] = []
        self._removed: List[DiffLine] = []
        self._context: List[DiffLine] = []
        self._all: List[DiffLine] = []

        # Running line number cursors
        self._old_no: int = old_start
        self._new_no: int = new_start
        self._raw_lines: List[str] = [hunk_header]

    def push_added(self, content: str) -> None:
        line = DiffLine(
            line_type=LineType.ADDED,
            content=content,
            new_line_no=self._new_no,
            old_line_no=None,
        )
        self._added.append(line)
        self._all.append(line)
        self._raw_lines.append(f"+{content}")
        self._new_no += 1

    def push_removed(self, content: str) -> None:
        line = DiffLine(
            line_type=LineType.REMOVED,
            content=content,
            new_line_no=None,
            old_line_no=self._old_no,
        )
        self._removed.append(line)
        self._all.append(line)
        self._raw_lines.append(f"-{content}")
        self._old_no += 1

    def push_context(self, content: str) -> None:
        line = DiffLine(
            line_type=LineType.CONTEXT,
            content=content,
            new_line_no=self._new_no,
            old_line_no=self._old_no,
        )
        self._context.append(line)
        self._all.append(line)
        self._raw_lines.append(f" {content}")
        self._old_no += 1
        self._new_no += 1

    def build(self, filename: str, language: Optional[str]) -> DiffHunk:
        return DiffHunk(
            file=filename,
            hunk_header=self.hunk_header,
            old_start=self.old_start,
            old_count=self.old_count,
            new_start=self.new_start,
            new_count=self.new_count,
            added_lines=list(self._added),
            removed_lines=list(self._removed),
            context_lines=list(self._context),
            all_lines=list(self._all),
            language=language,
            raw_diff="\n".join(self._raw_lines),
        )
