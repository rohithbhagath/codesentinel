"""
Language Detector

Maps file extensions to programming language names using a tree-sitter-compatible
grammar identifier. Falls back to shebang parsing for extensionless files.

The language names returned match tree-sitter grammar package conventions
(e.g., "python", "javascript", "go") so callers can optionally load the
corresponding tree-sitter grammar for AST-level analysis.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Extension → tree-sitter language name map
# ---------------------------------------------------------------------------

_EXT_TO_LANGUAGE: dict[str, str] = {
    # Python
    ".py": "python",
    ".pyi": "python",
    ".pyw": "python",

    # JavaScript / TypeScript
    ".js": "javascript",
    ".cjs": "javascript",
    ".mjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".d.ts": "typescript",

    # Web
    ".html": "html",
    ".htm": "html",
    ".css": "css",
    ".scss": "scss",
    ".sass": "scss",
    ".less": "css",
    ".svelte": "svelte",
    ".vue": "vue",

    # Systems
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".cs": "c_sharp",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".m": "objc",
    ".mm": "objc",
    ".zig": "zig",

    # JVM / Scripting
    ".scala": "scala",
    ".groovy": "groovy",
    ".clj": "clojure",
    ".cljs": "clojure",

    # Shell / Scripting
    ".sh": "bash",
    ".bash": "bash",
    ".zsh": "bash",
    ".fish": "fish",
    ".ps1": "powershell",
    ".bat": "powershell",
    ".cmd": "powershell",

    # Data / Config / Markup
    ".json": "json",
    ".jsonc": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".xml": "xml",
    ".graphql": "graphql",
    ".gql": "graphql",
    ".proto": "proto",

    # Documentation
    ".md": "markdown",
    ".mdx": "markdown",
    ".rst": "rst",
    ".tex": "latex",

    # Database / Query
    ".sql": "sql",
    ".prisma": "prisma",

    # Infrastructure
    ".tf": "hcl",
    ".tfvars": "hcl",
    ".hcl": "hcl",
    ".dockerfile": "dockerfile",
    ".nix": "nix",

    # Ruby
    ".rb": "ruby",
    ".rake": "ruby",
    ".gemspec": "ruby",
    ".ru": "ruby",

    # PHP
    ".php": "php",

    # Elixir / Erlang
    ".ex": "elixir",
    ".exs": "elixir",
    ".erl": "erlang",
    ".hrl": "erlang",

    # Haskell / Functional
    ".hs": "haskell",
    ".lhs": "haskell",
    ".ml": "ocaml",
    ".mli": "ocaml",
    ".fs": "fsharp",
    ".fsx": "fsharp",

    # Lua / R / Julia
    ".lua": "lua",
    ".r": "r",
    ".R": "r",
    ".jl": "julia",

    # Other
    ".dart": "dart",
    ".nim": "nim",
    ".v": "verilog",
    ".sv": "verilog",
    ".vhd": "vhdl",
    ".vhdl": "vhdl",
}

# Special filenames with no extension (exact match)
_FILENAME_TO_LANGUAGE: dict[str, str] = {
    "Dockerfile": "dockerfile",
    "Makefile": "makefile",
    "makefile": "makefile",
    "GNUmakefile": "makefile",
    "Rakefile": "ruby",
    "Gemfile": "ruby",
    "Guardfile": "ruby",
    "Vagrantfile": "ruby",
    "Podfile": "ruby",
    "Fastfile": "ruby",
    "Appfile": "ruby",
    "Matchfile": "ruby",
    "BUILD": "starlark",
    "WORKSPACE": "starlark",
    ".bashrc": "bash",
    ".bash_profile": "bash",
    ".zshrc": "bash",
    ".profile": "bash",
    "CMakeLists.txt": "cmake",
    ".gitignore": "gitignore",
    ".dockerignore": "gitignore",
}

# Shebang → language map
_SHEBANG_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"python3?"), "python"),
    (re.compile(r"node"), "javascript"),
    (re.compile(r"ruby"), "ruby"),
    (re.compile(r"perl"), "perl"),
    (re.compile(r"bash|sh|zsh|fish|dash"), "bash"),
    (re.compile(r"php"), "php"),
    (re.compile(r"lua"), "lua"),
    (re.compile(r"Rscript"), "r"),
]


def detect_language(filename: str, first_line: Optional[str] = None) -> Optional[str]:
    """
    Detect the programming language for a given filename.

    Detection order:
    1. Exact filename match (e.g., Dockerfile, Makefile)
    2. Double extension match (e.g., .d.ts → typescript)
    3. Single extension match
    4. Shebang line from first_line (for extensionless files)

    Returns a tree-sitter grammar name string, or None if unknown.
    """
    path = Path(filename)
    base = path.name

    # 1. Exact filename (no extension)
    if base in _FILENAME_TO_LANGUAGE:
        return _FILENAME_TO_LANGUAGE[base]

    # 2. Double extension (.d.ts, .test.ts, etc.)
    suffixes = path.suffixes
    if len(suffixes) >= 2:
        double_ext = "".join(suffixes[-2:]).lower()
        if double_ext in _EXT_TO_LANGUAGE:
            return _EXT_TO_LANGUAGE[double_ext]

    # 3. Single extension
    if suffixes:
        ext = suffixes[-1].lower()
        if ext in _EXT_TO_LANGUAGE:
            return _EXT_TO_LANGUAGE[ext]

    # 4. Shebang detection
    if first_line and first_line.startswith("#!"):
        shebang = first_line[2:].strip()
        for pattern, language in _SHEBANG_PATTERNS:
            if pattern.search(shebang):
                return language

    return None


def detect_language_from_patch(filename: str, patch: Optional[str] = None) -> Optional[str]:
    """
    Convenience wrapper that extracts the first content line from a patch
    and uses it for shebang detection as a fallback.
    """
    first_content_line: Optional[str] = None
    if patch:
        for line in patch.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                first_content_line = line[1:]
                break

    return detect_language(filename, first_line=first_content_line)
