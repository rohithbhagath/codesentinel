"""
Flake8 Tool Runner

Configures and parses Flake8 static syntax and styling checks.
"""

from __future__ import annotations

import logging
import re
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class Flake8ToolRunner(BaseToolRunner):
    """
    Runner for Flake8 style and syntax checker.
    """

    # Matches lines like: 'path/to/file.py:10:5: E225 missing whitespace around operator'
    # or Windows styled 'C:\path\to\file.py:10:5: E225 msg'
    # Pattern explanation:
    # ^(.*?):(\d+):(?:\d+):?\s+([A-Z]\d+)\s+(.+)$
    # Group 1: File path
    # Group 2: Line number
    # Group 3: Rule ID (e.g. E225)
    # Group 4: Finding message
    _PATTERN = re.compile(r"^(.*?):(\d+):(?:\d+):?\s+([A-Z]\d+)\s+(.+)$")

    @property
    def tool_name(self) -> str:
        return "flake8"

    @property
    def docker_image(self) -> str:
        return "alpine/flake8:latest"

    def get_command(self) -> List[str]:
        # Scan current working directory (.) inside container
        return ["flake8", "."]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        
        # Merge stdout and stderr, as flake8 syntax errors can occasionally write to stderr
        output = stdout + "\n" + stderr
        
        for line in output.splitlines():
            line = line.strip()
            if not line:
                continue

            match = self._PATTERN.match(line)
            if not match:
                continue

            path = match.group(1).strip()
            # Normalize path (strip leading ./ if present)
            if path.startswith("./"):
                path = path[2:]

            line_no = int(match.group(2))
            rule_id = match.group(3)
            message = match.group(4)
            
            # Severity mapping:
            # E901, E902, F821, F822, F823 are compile/import/syntax errors -> error
            if rule_id.startswith("E9") or rule_id.startswith("F82") or "SyntaxError" in message:
                severity = "error"
            else:
                severity = "warning"
                
            # Category mapping:
            # F-rules (Pyflakes) represent logic bugs. Others (E, W, C, N) represent coding style.
            if rule_id.startswith("F"):
                category = "bug"
            else:
                category = "style"

            findings.append(
                ToolFinding(
                    tool_name=self.tool_name,
                    file_path=path,
                    line_number=line_no,
                    severity=severity,
                    category=category,
                    message=message,
                    code_snippet=None,  # Flake8 output doesn't include the code snippet natively
                    suggestion=f"Fix style issue: {rule_id}",
                    rule_id=rule_id,
                )
            )

        return findings
