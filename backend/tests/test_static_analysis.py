"""
Unit Tests for Static Analysis Pipeline

Tests:
  - DockerSandbox argument building and execution (using mocked subprocesses)
  - Semgrep JSON parser output mapping
  - Bandit JSON parser output mapping
  - ESLint JSON parser output mapping
  - Flake8 regex line parser output mapping
  - golangci-lint JSON parser output mapping
  - osv-scanner JSON vulnerability output mapping
  - Concurrent pipeline coordination and result aggregation
"""

from __future__ import annotations

import sys
import os
import json
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

# Adjust path to find app module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.static_analysis.models import ToolFinding, StaticAnalysisResult
from app.static_analysis.sandbox.docker_sandbox import DockerSandbox
from app.static_analysis.tool_runners.semgrep import SemgrepToolRunner
from app.static_analysis.tool_runners.bandit import BanditToolRunner
from app.static_analysis.tool_runners.eslint import EslintToolRunner
from app.static_analysis.tool_runners.flake8 import Flake8ToolRunner
from app.static_analysis.tool_runners.golangci_lint import GolangciLintToolRunner
from app.static_analysis.tool_runners.osv_scanner import OsvScannerToolRunner
from app.static_analysis.pipeline import StaticAnalysisPipeline


# ── Docker Sandbox Tests ─────────────────────────────────────────────────────

@pytest.mark.asyncio
class TestDockerSandbox:

    @patch("shutil.which")
    async def test_is_available(self, mock_which):
        mock_which.return_value = "/usr/local/bin/docker"
        sandbox = DockerSandbox()
        assert sandbox.is_available()

        mock_which.return_value = None
        assert not sandbox.is_available()

    @patch("shutil.which")
    @patch("asyncio.create_subprocess_exec")
    async def test_run_success(self, mock_exec, mock_which):
        mock_which.return_value = "/usr/bin/docker"
        
        # Setup mock subprocess
        mock_proc = AsyncMock()
        mock_proc.communicate.return_value = (b"mock stdout", b"mock stderr")
        mock_proc.returncode = 0
        mock_exec.return_value = mock_proc
        
        sandbox = DockerSandbox()
        # Use existing folder path for mount dir validation
        cwd = os.getcwd()
        exit_code, stdout, stderr = await sandbox.run(
            image_name="test-image",
            command_args=["run-check"],
            host_src_dir=cwd
        )
        
        assert exit_code == 0
        assert stdout == "mock stdout"
        assert stderr == "mock stderr"
        
        # Verify docker run was executed with --network none, volume mounts, and read-only
        mock_exec.assert_called_once()
        args = mock_exec.call_args[0]
        assert args[0] == "docker"
        assert "run" in args
        assert "--rm" in args
        assert "--network" in args
        assert "none" in args
        # Check volume mount formatting
        mount_arg = f"{cwd}:/src:ro"
        assert any(mount_arg in a for a in args)

    @patch("shutil.which")
    @patch("asyncio.create_subprocess_exec")
    async def test_run_timeout(self, mock_exec, mock_which):
        mock_which.return_value = "/usr/bin/docker"
        
        # Mock communicate throwing TimeoutError
        mock_proc = AsyncMock()
        mock_proc.communicate.side_effect = asyncio.TimeoutError()
        mock_exec.return_value = mock_proc
        
        sandbox = DockerSandbox()
        exit_code, stdout, stderr = await sandbox.run(
            image_name="test-image",
            command_args=["run-check"],
            host_src_dir=os.getcwd(),
            timeout_seconds=1
        )
        
        assert exit_code == -1
        assert "timeout" in stderr.lower()
        mock_proc.kill.assert_called_once()


# ── Individual Tool Runner Tests ─────────────────────────────────────────────

class TestToolRunners:

    def test_semgrep_parser(self):
        mock_output = {
            "results": [
                {
                    "path": "app/auth.py",
                    "start": {"line": 12},
                    "extra": {
                        "severity": "ERROR",
                        "message": "Use of hardcoded secret key.",
                        "lines": "secret = 'super-secret-key'",
                        "metadata": {"category": "security", "suggested_fix": "Use env var"}
                    },
                    "check_id": "rules.security.hardcoded-secret"
                }
            ]
        }
        stdout = json.dumps(mock_output)
        runner = SemgrepToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 1
        f = findings[0]
        assert f.tool_name == "semgrep"
        assert f.file_path == "app/auth.py"
        assert f.line_number == 12
        assert f.severity == "error"
        assert f.category == "security"
        assert "hardcoded secret" in f.message.lower()
        assert f.code_snippet == "secret = 'super-secret-key'"
        assert f.suggestion == "Use env var"
        assert f.rule_id == "rules.security.hardcoded-secret"

    def test_bandit_parser(self):
        mock_output = {
            "results": [
                {
                    "filename": "./app/utils.py",
                    "line_number": 45,
                    "issue_severity": "MEDIUM",
                    "issue_text": "Use of unsafe md5 hashing.",
                    "code": "hashlib.md5(data)",
                    "test_id": "B303",
                    "more_info": "https://bandit-docs/B303"
                }
            ]
        }
        stdout = json.dumps(mock_output)
        runner = BanditToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 1
        f = findings[0]
        assert f.tool_name == "bandit"
        assert f.file_path == "app/utils.py"  # stripped './'
        assert f.line_number == 45
        assert f.severity == "warning"  # MEDIUM -> warning
        assert f.category == "security"
        assert "md5" in f.message.lower()
        assert f.code_snippet == "hashlib.md5(data)"
        assert "B303" in f.suggestion
        assert f.rule_id == "B303"

    def test_eslint_parser(self):
        mock_output = [
            {
                "filePath": "/src/src/components/button.tsx",
                "messages": [
                    {
                        "line": 8,
                        "severity": 2,  # error
                        "message": "Unexpected eval().",
                        "ruleId": "no-eval",
                        "source": "eval('abc')"
                    },
                    {
                        "line": 15,
                        "severity": 1,  # warning
                        "message": "Missing semicolon.",
                        "ruleId": "semi",
                        "source": "const x = 1"
                    }
                ]
            }
        ]
        stdout = json.dumps(mock_output)
        runner = EslintToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 2
        f1, f2 = findings[0], findings[1]
        
        assert f1.file_path == "src/components/button.tsx"
        assert f1.line_number == 8
        assert f1.severity == "error"
        assert f1.category == "security"  # eval is mapped to security
        assert f1.rule_id == "no-eval"
        
        assert f2.file_path == "src/components/button.tsx"
        assert f2.line_number == 15
        assert f2.severity == "warning"
        assert f2.category == "style"
        assert f2.rule_id == "semi"

    def test_flake8_parser(self):
        stdout = (
            "app/models.py:20:5: E225 missing whitespace around operator\n"
            "./app/views.py:55:10: F821 undefined name 'var_name'\n"
            "app/syntax.py:1:1: E901 SyntaxError: invalid syntax\n"
        )
        runner = Flake8ToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 3
        f1, f2, f3 = findings[0], findings[1], findings[2]
        
        assert f1.file_path == "app/models.py"
        assert f1.line_number == 20
        assert f1.severity == "warning"
        assert f1.category == "style"
        assert f1.rule_id == "E225"
        
        assert f2.file_path == "app/views.py"
        assert f2.line_number == 55
        assert f2.severity == "error"
        assert f2.category == "bug"  # F-rules map to bug
        assert f2.rule_id == "F821"
        
        assert f3.file_path == "app/syntax.py"
        assert f3.line_number == 1
        assert f3.severity == "error"  # E901 SyntaxError maps to error
        assert f3.category == "style"
        assert f3.rule_id == "E901"

    def test_golangci_lint_parser(self):
        mock_output = {
            "Issues": [
                {
                    "Pos": {
                        "Filename": "/src/main.go",
                        "Line": 14
                    },
                    "Text": "Gosec: Weak random number generator",
                    "FromLinter": "gosec",
                    "SourceLines": ["rand.Seed(time.Now().UnixNano())"]
                }
            ]
        }
        stdout = json.dumps(mock_output)
        runner = GolangciLintToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 1
        f = findings[0]
        assert f.file_path == "main.go"
        assert f.line_number == 14
        assert f.severity == "error"  # gosec maps to error
        assert f.category == "security"  # gosec maps to security
        assert f.rule_id == "gosec"
        assert f.code_snippet == "rand.Seed(time.Now().UnixNano())"

    def test_osv_scanner_parser(self):
        mock_output = {
            "results": [
                {
                    "source": {
                        "path": "/src/poetry.lock",
                        "type": "lockfile"
                    },
                    "packages": [
                        {
                            "package": {
                                "name": "requests",
                                "version": "2.28.1",
                                "ecosystem": "PyPI"
                            },
                            "vulnerabilities": [
                                {
                                    "id": "GHSA-r683-j23x-rc9y",
                                    "summary": "Leaks credentials on cross-domain redirect"
                                }
                            ]
                        }
                    ]
                }
            ]
        }
        stdout = json.dumps(mock_output)
        runner = OsvScannerToolRunner()
        findings = runner.parse_output(stdout, "")
        
        assert len(findings) == 1
        f = findings[0]
        assert f.file_path == "poetry.lock"
        assert f.line_number is None  # lockfile is file-level
        assert f.severity == "critical"
        assert f.category == "security"
        assert "GHSA-r683-j23x-rc9y" in f.message
        assert "requests" in f.message
        assert f.rule_id == "GHSA-r683-j23x-rc9y"
        assert f.code_snippet == "requests == 2.28.1"


# ── Pipeline Orchestration Tests ─────────────────────────────────────────────

@pytest.mark.asyncio
class TestStaticAnalysisPipeline:

    async def test_pipeline_runs_concurrently(self):
        # Mock DockerSandbox to return results instantly
        mock_sandbox = MagicMock()
        mock_sandbox.is_available.return_value = True
        
        async def mock_run(image_name, command_args, host_src_dir, timeout_seconds):
            # return success code with simple mock responses
            if "bandit" in image_name:
                return 0, '{"results": []}', ""
            elif "semgrep" in image_name:
                return 0, '{"results": []}', ""
            return 0, "", ""
            
        mock_sandbox.run = mock_run

        pipeline = StaticAnalysisPipeline(sandbox=mock_sandbox)
        
        # Run bandit and semgrep
        results = await pipeline.run_pipeline(
            tools=["bandit", "semgrep"],
            host_src_dir=os.getcwd()
        )
        
        assert len(results) == 2
        assert "bandit" in results
        assert "semgrep" in results
        assert results["bandit"].status == "success"
        assert results["semgrep"].status == "success"

    async def test_pipeline_aborts_when_docker_missing(self):
        mock_sandbox = MagicMock()
        mock_sandbox.is_available.return_value = False
        
        pipeline = StaticAnalysisPipeline(sandbox=mock_sandbox)
        results = await pipeline.run_pipeline(
            tools=["bandit"],
            host_src_dir=os.getcwd()
        )
        
        assert len(results) == 1
        assert results["bandit"].status == "failed"
        assert "Docker is not available" in results["bandit"].stderr

    async def test_pipeline_handles_unsupported_tool(self):
        mock_sandbox = MagicMock()
        mock_sandbox.is_available.return_value = True
        
        pipeline = StaticAnalysisPipeline(sandbox=mock_sandbox)
        results = await pipeline.run_pipeline(
            tools=["unknown-scanner"],
            host_src_dir=os.getcwd()
        )
        
        assert len(results) == 1
        assert results["unknown-scanner"].status == "failed"
        assert "not supported" in results["unknown-scanner"].stderr
