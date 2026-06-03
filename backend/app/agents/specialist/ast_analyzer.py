"""
Python AST Rule Analyzer

Performs static analysis on Python files changed in a PR using the built-in `ast` module.
This provides fast, deterministic, and free reviews for common anti-patterns before/during LLM analysis.
"""

from __future__ import annotations

import ast
import re
from typing import List, Optional
from app.agents.pr_ingestor.models import FileChange, FileStatus, LineType
from app.agents.specialist.models import AgentFinding, Severity

# Patterns to identify test files
_TEST_FILE_PATTERNS = ("test_", "_test.", ".test.", ".spec.", "/tests/", "/test/")


class ASTVisitor(ast.NodeVisitor):
    """
    AST visitor to check for anti-patterns in Python code.
    """
    def __init__(self, filename: str, is_test_file: bool):
        self.filename = filename
        self.is_test_file = is_test_file
        self.findings: List[AgentFinding] = []
        self.current_function: Optional[str] = None
        self.in_async_function = False

    def add_finding(
        self,
        line: int,
        severity: Severity,
        category: str,
        message: str,
        code_snippet: Optional[str],
        suggestion: str,
        rule_id: str,
    ):
        self.findings.append(
            AgentFinding(
                file_path=self.filename,
                line_number=line,
                severity=severity,
                category=category,
                message=message,
                code_snippet=code_snippet,
                suggestion=suggestion,
                rule_id=rule_id,
                confidence=1.0,
            )
        )

    # ── Check: Bare excepts and generic exception catching ────────────────────
    def visit_Try(self, node: ast.Try):
        for handler in node.handlers:
            # Bare except: 'except:'
            if handler.type is None:
                self.add_finding(
                    line=handler.lineno,
                    severity=Severity.WARNING,
                    category="bug",
                    message="Bare 'except:' handler catches all exceptions, including SystemExit and KeyboardInterrupt.",
                    code_snippet="except:",
                    suggestion="Catch specific exceptions (e.g. 'except Exception:' or 'except ValueError:') instead of a bare except.",
                    rule_id="BUG-BARE-EXCEPT",
                )
            # BaseException or Exception when caught without specific handling
            elif isinstance(handler.type, ast.Name) and handler.type.id == "BaseException":
                self.add_finding(
                    line=handler.lineno,
                    severity=Severity.WARNING,
                    category="bug",
                    message="Catching 'BaseException' is discouraged as it catches system-exiting exceptions.",
                    code_snippet="except BaseException:",
                    suggestion="Catch 'Exception' or a subclass of it.",
                    rule_id="BUG-BASE-EXCEPTION",
                )
        self.generic_visit(node)

    # ── Check: Mutable defaults & high complexity & arguments ────────────────
    def visit_FunctionDef(self, node: ast.FunctionDef):
        self._check_function_rules(node, is_async=False)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        self._check_function_rules(node, is_async=True)

    def _check_function_rules(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool):
        old_func = self.current_function
        old_async = self.in_async_function
        self.current_function = node.name
        self.in_async_function = is_async

        # 1. Missing Docstring (Documentation)
        has_docstring = (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        )
        if not has_docstring and not self.is_test_file and not node.name.startswith("_"):
            self.add_finding(
                line=node.lineno,
                severity=Severity.INFO,
                category="documentation",
                message=f"Function '{node.name}' is missing a docstring.",
                code_snippet=f"def {node.name}(...):",
                suggestion="Add a docstring describing the function's parameters, return value, and behavior.",
                rule_id="DOC-MISSING-DOCSTRING",
            )

        # 2. Too many arguments (Code Quality)
        total_args = len(node.args.args)
        if total_args > 5:
            self.add_finding(
                line=node.lineno,
                severity=Severity.WARNING,
                category="quality",
                message=f"Function '{node.name}' has too many arguments ({total_args} > 5).",
                code_snippet=f"def {node.name}(...):",
                suggestion="Refactor the function to accept a config object / Pydantic model, or split it up.",
                rule_id="QUAL-TOO-MANY-ARGS",
            )

        # 3. Dangerous mutable default arguments (Bug)
        for default in node.args.defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                type_name = type(default).__name__.lower()
                self.add_finding(
                    line=default.lineno,
                    severity=Severity.ERROR,
                    category="bug",
                    message=f"Dangerous mutable default argument of type '{type_name}' in function '{node.name}'.",
                    code_snippet=f"default={default}",
                    suggestion="Use 'None' as default value and initialize the mutable object inside the function body.",
                    rule_id="BUG-MUTABLE-DEFAULT",
                )

        # 4. Complexity check (Cognitive complexity)
        complexity = 1
        for sub_node in ast.walk(node):
            if isinstance(sub_node, (ast.If, ast.For, ast.While, ast.ExceptHandler)):
                complexity += 1
            elif isinstance(sub_node, ast.BoolOp):
                complexity += len(sub_node.values) - 1

        if complexity > 10:
            self.add_finding(
                line=node.lineno,
                severity=Severity.WARNING,
                category="quality",
                message=f"Function '{node.name}' has high cognitive complexity ({complexity} > 10).",
                code_snippet=f"def {node.name}(...):",
                suggestion="Extract nested blocks into helper functions to improve readability and testability.",
                rule_id="QUAL-HIGH-COMPLEXITY",
            )

        self.generic_visit(node)
        self.current_function = old_func
        self.in_async_function = old_async

    # ── Check: Security (eval/exec, secrets) and Performance (blocking calls) ──
    def visit_Call(self, node: ast.Call):
        # 1. Insecure functions (eval, exec, input)
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
            if func_name in ("eval", "exec"):
                self.add_finding(
                    line=node.lineno,
                    severity=Severity.CRITICAL,
                    category="security",
                    message=f"Use of insecure function '{func_name}' detected.",
                    code_snippet=f"{func_name}(...)",
                    suggestion="Avoid eval/exec. Reconstruct logic using safe parsing libraries or pre-defined maps.",
                    rule_id="SEC-INSECURE-EVAL-EXEC",
                )

        # 2. blocking time.sleep inside async functions (Performance)
        elif isinstance(node.func, ast.Attribute):
            if (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "time"
                and node.func.attr == "sleep"
                and self.in_async_function
            ):
                self.add_finding(
                    line=node.lineno,
                    severity=Severity.ERROR,
                    category="performance",
                    message="Synchronous 'time.sleep()' used in async function blocks the event loop.",
                    code_snippet="time.sleep(...)",
                    suggestion="Use 'await asyncio.sleep(...)' instead.",
                    rule_id="PERF-SYNC-SLEEP-IN-ASYNC",
                )

            # tempfile.mktemp (Security)
            elif (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "tempfile"
                and node.func.attr == "mktemp"
            ):
                self.add_finding(
                    line=node.lineno,
                    severity=Severity.WARNING,
                    category="security",
                    message="Use of insecure 'tempfile.mktemp()' is deprecated and vulnerable to race conditions.",
                    code_snippet="tempfile.mktemp(...)",
                    suggestion="Use 'tempfile.mkstemp()' or 'tempfile.TemporaryFile()' instead.",
                    rule_id="SEC-MKTEMP-VULN",
                )

            # pickle.loads (Security)
            elif (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "pickle"
                and node.func.attr in ("loads", "load")
            ):
                self.add_finding(
                    line=node.lineno,
                    severity=Severity.CRITICAL,
                    category="security",
                    message="Deserializing untrusted data with 'pickle.load' or 'pickle.loads' can lead to arbitrary code execution.",
                    code_snippet="pickle.loads(...)",
                    suggestion="Use safer serialization formats such as JSON, Protocol Buffers, or msgpack.",
                    rule_id="SEC-PICKLE-LOAD",
                )

        self.generic_visit(node)

    # ── Check: Hardcoded credentials & Globals ───────────────────────────────
    def visit_Assign(self, node: ast.Assign):
        # Check for hardcoded API keys/passwords
        for target in node.targets:
            if isinstance(target, ast.Name):
                name = target.id.lower()
                # If target variable name looks like credential/key/secret
                if any(x in name for x in ("secret", "token", "password", "passwd", "api_key", "apikey", "private_key")):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        val = node.value.value
                        # Basic entropy/length check: keys are usually non-empty, somewhat long
                        if len(val) > 6 and not re.search(r"^\$\{[A-Z0-9_]+\}$", val) and not val.startswith("env."):
                            self.add_finding(
                                line=node.lineno,
                                severity=Severity.CRITICAL,
                                category="security",
                                message=f"Potential hardcoded secret detected in variable assignment '{target.id}'.",
                                code_snippet=f"{target.id} = '...'",
                                suggestion="Move credentials and tokens to environment variables or secret managers.",
                                rule_id="SEC-HARDCODED-SECRET",
                            )

        self.generic_visit(node)

    # ── Check: Assert statements in production code ──────────────────────────
    def visit_Assert(self, node: ast.Assert):
        if not self.is_test_file:
            self.add_finding(
                line=node.lineno,
                severity=Severity.WARNING,
                category="quality",
                message="Assert statement used in production code. Python can optimize asserts away with the -O flag, skipping validations.",
                code_snippet="assert ...",
                suggestion="Use explicit conditional checks and raise ValueError, TypeError, or custom exceptions instead.",
                rule_id="QUAL-ASSERT-PROD",
            )
        self.generic_visit(node)


def analyze_file(file_change: FileChange) -> List[AgentFinding]:
    """
    Run AST rules on the given FileChange object.
    
    If the file is newly added, we reconstruct its complete content.
    If it is modified, we try to parse it. If parsing fails (e.g. because we only have hunks),
    we fall back to scanning each hunk's added lines.
    """
    if not (file_change.language == "python" or file_change.filename.endswith(".py")):
        return []

    is_test_file = any(pat in file_change.filename.lower() for pat in _TEST_FILE_PATTERNS)
    findings: List[AgentFinding] = []

    # ── Try parsing whole file (either added file or full patch available) ───
    source_code = None
    if file_change.status == FileStatus.ADDED:
        # Reconstruct file content from added lines
        lines: List[str] = []
        for hunk in file_change.hunks:
            for line in hunk.added_lines:
                lines.append(line.content)
        source_code = "\n".join(lines)
    elif file_change.patch:
        # We might have a full patch if it's small, or we can try to use it
        source_code = file_change.patch

    if source_code:
        try:
            tree = ast.parse(source_code)
            visitor = ASTVisitor(file_change.filename, is_test_file)
            visitor.visit(tree)
            return visitor.findings
        except SyntaxError:
            # Fall back to hunk-level scanning if parsing the whole file fails
            pass

    # ── Fallback: Hunk-by-hunk analysis for partial diffs ────────────────────
    # For modified files, we parse each individual hunk if it forms a valid Python block,
    # or perform simple line-by-line checks for key issues.
    for hunk in file_change.hunks:
        added_block = "\n".join(line.content for line in hunk.added_lines)
        if not added_block.strip():
            continue

        # Try parsing hunk block by dedenting it (in case it's a method body)
        dedented_block = _dedent_code(added_block)
        try:
            tree = ast.parse(dedented_block)
            visitor = ASTVisitor(file_change.filename, is_test_file)
            visitor.visit(tree)
            # Adjust line numbers back to their original line in the file
            for finding in visitor.findings:
                if finding.line_number is not None:
                    # Map the relative line offset back to the PR file's line number
                    # Dedented block lines are 1-indexed. Find corresponding line in hunk.added_lines.
                    idx = finding.line_number - 1
                    if 0 <= idx < len(hunk.added_lines):
                        finding.line_number = hunk.added_lines[idx].new_line_no or hunk.added_lines[idx].old_line_no
            findings.extend(visitor.findings)
        except SyntaxError:
            # Syntactic fragment. Fall back to regex/line checks.
            findings.extend(_regex_line_check(hunk, file_change.filename, is_test_file))

    return findings


def _dedent_code(code: str) -> str:
    """Helper to remove common leading indentation from code snippets."""
    lines = code.splitlines()
    if not lines:
        return code
    # Find minimum non-empty indentation
    min_indent = None
    for line in lines:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if min_indent is None or indent < min_indent:
            min_indent = indent
    
    if min_indent:
        return "\n".join(line[min_indent:] if len(line) >= min_indent else line for line in lines)
    return code


def _regex_line_check(hunk, filename: str, is_test_file: bool) -> List[AgentFinding]:
    """
    Regex-based fallback checks when the code fragment cannot be parsed as a standalone AST.
    """
    findings: List[AgentFinding] = []
    
    for line in hunk.added_lines:
        content = line.content.strip()
        line_no = line.new_line_no or line.old_line_no
        
        # 1. Bare except
        if re.match(r"^except\s*:$", content):
            findings.append(
                AgentFinding(
                    file_path=filename,
                    line_number=line_no,
                    severity=Severity.WARNING,
                    category="bug",
                    message="Bare 'except:' handler catches all exceptions, including SystemExit.",
                    code_snippet=content,
                    suggestion="Catch specific exceptions instead of a bare except.",
                    rule_id="BUG-BARE-EXCEPT",
                )
            )
            
        # 2. Hardcoded secrets
        secret_match = re.search(
            r"(secret|token|password|passwd|api_key|apikey|private_key)\s*=\s*['\"]([^'\"]+)['\"]",
            content,
            re.IGNORECASE
        )
        if secret_match:
            val = secret_match.group(2)
            if len(val) > 6 and not re.search(r"^\$\{[A-Z0-9_]+\}$", val) and not val.startswith("env."):
                findings.append(
                    AgentFinding(
                        file_path=filename,
                        line_number=line_no,
                        severity=Severity.CRITICAL,
                        category="security",
                        message="Potential hardcoded secret detected in variable assignment.",
                        code_snippet=content,
                        suggestion="Move credentials to environment variables or secret managers.",
                        rule_id="SEC-HARDCODED-SECRET",
                    )
                )
                
        # 3. Eval/exec
        if re.search(r"\b(eval|exec)\s*\(", content):
            findings.append(
                AgentFinding(
                    file_path=filename,
                    line_number=line_no,
                    severity=Severity.CRITICAL,
                    category="security",
                    message="Use of insecure 'eval' or 'exec' detected.",
                    code_snippet=content,
                    suggestion="Avoid eval/exec. Reconstruct logic using safe maps or serializers.",
                    rule_id="SEC-INSECURE-EVAL-EXEC",
                )
            )

        # 4. time.sleep (rough check)
        if "time.sleep(" in content and "async def" in hunk.raw_diff:  # heuristic check if async func is nearby
            findings.append(
                AgentFinding(
                    file_path=filename,
                    line_number=line_no,
                    severity=Severity.ERROR,
                    category="performance",
                    message="Synchronous 'time.sleep()' call in potentially async context.",
                    code_snippet=content,
                    suggestion="Use 'await asyncio.sleep(...)' instead.",
                    rule_id="PERF-SYNC-SLEEP-IN-ASYNC",
                )
            )
            
    return findings
