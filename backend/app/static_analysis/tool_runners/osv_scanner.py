"""
OSV Scanner Tool Runner

Configures and parses Google OSV-scanner dependency vulnerability checks.
"""

from __future__ import annotations

import json
import logging
from typing import List
from app.static_analysis.models import ToolFinding
from app.static_analysis.tool_runners.base_runner import BaseToolRunner

logger = logging.getLogger(__name__)


class OsvScannerToolRunner(BaseToolRunner):
    """
    Runner for OSV-scanner tracking known vulnerabilities in dependencies.
    """

    @property
    def tool_name(self) -> str:
        return "osv-scanner"

    @property
    def docker_image(self) -> str:
        return "ghcr.io/google/osv-scanner:latest"

    def get_command(self) -> List[str]:
        # --json: JSON output format
        # -r: recursive search
        # .: scan current directory for lockfiles/manifests
        return ["osv-scanner", "--json", "-r", "."]

    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        findings: List[ToolFinding] = []
        if not stdout.strip():
            return findings

        try:
            data = json.loads(stdout)
            results = data.get("results", [])
            for res in results:
                source = res.get("source", {})
                path = source.get("path", "")
                
                # Make relative if it contains absolute /src/ prefix
                if path.startswith("/src/"):
                    path = path[5:]
                elif path.startswith("/src"):
                    path = path[4:]

                packages = res.get("packages", [])
                for pkg_item in packages:
                    package_meta = pkg_item.get("package", {})
                    pkg_name = package_meta.get("name", "unknown")
                    pkg_ver = package_meta.get("version", "")
                    pkg_eco = package_meta.get("ecosystem", "")

                    vulnerabilities = pkg_item.get("vulnerabilities", [])
                    for vuln in vulnerabilities:
                        vuln_id = vuln.get("id", "OSV-VULN")
                        summary = vuln.get("summary", "")
                        details = vuln.get("details", "")
                        
                        message = f"Vulnerability {vuln_id} in {pkg_name}@{pkg_ver} ({pkg_eco})."
                        if summary:
                            message += f" {summary}"
                        
                        suggestion = f"Upgrade package '{pkg_name}' to a patched version to resolve {vuln_id}."
                        
                        findings.append(
                            ToolFinding(
                                tool_name=self.tool_name,
                                file_path=path,
                                line_number=None,  # Lockfile vulnerabilities are file-level
                                severity="critical",  # Vulnerabilities are critical
                                category="security",
                                message=message,
                                code_snippet=f"{pkg_name} == {pkg_ver}" if pkg_ver else pkg_name,
                                suggestion=suggestion,
                                rule_id=vuln_id,
                            )
                        )
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse OSV-scanner JSON output: {e}. Output was: {stdout[:500]}")

        return findings
