"""
Static Analysis Pipeline

Orchestrates concurrent executions of multiple static analysis tool runners inside the Docker sandbox.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Dict, List, Optional
from app.static_analysis.models import StaticAnalysisResult, ToolFinding
from app.static_analysis.sandbox.docker_sandbox import DockerSandbox
from app.static_analysis.tool_runners.base_runner import BaseToolRunner
from app.static_analysis.tool_runners.semgrep import SemgrepToolRunner
from app.static_analysis.tool_runners.bandit import BanditToolRunner
from app.static_analysis.tool_runners.eslint import EslintToolRunner
from app.static_analysis.tool_runners.flake8 import Flake8ToolRunner
from app.static_analysis.tool_runners.golangci_lint import GolangciLintToolRunner
from app.static_analysis.tool_runners.osv_scanner import OsvScannerToolRunner

logger = logging.getLogger(__name__)


class StaticAnalysisPipeline:
    """
    Coordinates and runs the static analysis toolset.
    """

    def __init__(
        self,
        sandbox: Optional[DockerSandbox] = None,
        runners: Optional[Dict[str, BaseToolRunner]] = None,
    ) -> None:
        self.sandbox = sandbox or DockerSandbox()
        
        # Register standard runners if not provided
        if runners is not None:
            self._runners = runners
        else:
            self._runners = {
                "semgrep": SemgrepToolRunner(),
                "bandit": BanditToolRunner(),
                "eslint": EslintToolRunner(),
                "flake8": Flake8ToolRunner(),
                "golangci-lint": GolangciLintToolRunner(),
                "osv-scanner": OsvScannerToolRunner(),
            }

    def get_registered_tools(self) -> List[str]:
        """Get names of all configured scanners."""
        return list(self._runners.keys())

    async def run_pipeline(
        self,
        tools: List[str],
        host_src_dir: str,
        timeout_per_tool: int = 180,
    ) -> Dict[str, StaticAnalysisResult]:
        """
        Executes selected tools concurrently on the host source folder.

        Args:
            tools:            List of tool identifier strings to run
            host_src_dir:     The folder of code on the host machine to inspect
            timeout_per_tool: Max time budget per tool run in seconds

        Returns:
            Dictionary mapping tool_name to StaticAnalysisResult
        """
        if not self.sandbox.is_available():
            logger.error("Static Analysis Pipeline aborted: Docker is not available.")
            return {
                tool: StaticAnalysisResult(
                    tool_name=tool,
                    findings=[],
                    status="failed",
                    stderr="Docker is not available on the host machine.",
                )
                for tool in tools
            }

        tasks = []
        for tool_name in tools:
            runner = self._runners.get(tool_name.lower())
            if not runner:
                # Return early failure result for unknown tool
                logger.warning(f"Requested static analysis tool '{tool_name}' is not registered.")
                res = StaticAnalysisResult(
                    tool_name=tool_name,
                    findings=[],
                    status="failed",
                    stderr=f"Static analysis tool '{tool_name}' is not supported.",
                )
                # Create a resolved task returning the error
                async def _dummy(r=res):
                    return r
                tasks.append(_dummy())
            else:
                tasks.append(self._run_tool(runner, host_src_dir, timeout_per_tool))

        # Run concurrently
        results_list = await asyncio.gather(*tasks)
        
        return {res.tool_name: res for res in results_list}

    async def _run_tool(
        self,
        runner: BaseToolRunner,
        host_src_dir: str,
        timeout: int,
    ) -> StaticAnalysisResult:
        """
        Run a single tool inside the docker sandbox and parse its output.
        """
        tool_name = runner.tool_name
        logger.info(f"Kicking off scanner: {tool_name}")

        try:
            exit_code, stdout, stderr = await self.sandbox.run(
                image_name=runner.docker_image,
                command_args=runner.get_command(),
                host_src_dir=host_src_dir,
                timeout_seconds=timeout,
            )

            if exit_code == -1:
                return StaticAnalysisResult(
                    tool_name=tool_name,
                    findings=[],
                    exit_code=exit_code,
                    status="failed",
                    stdout=stdout,
                    stderr=stderr or "Execution failed or timed out in sandbox.",
                )

            # Parse findings
            findings = runner.parse_output(stdout, stderr)
            
            return StaticAnalysisResult(
                tool_name=tool_name,
                findings=findings,
                exit_code=exit_code,
                status="success",
                stdout=stdout,
                stderr=stderr,
            )

        except Exception as e:
            logger.error(f"Error executing static runner '{tool_name}': {e}")
            return StaticAnalysisResult(
                tool_name=tool_name,
                findings=[],
                exit_code=-1,
                status="failed",
                stderr=f"Runner execution exception: {str(e)}",
            )
