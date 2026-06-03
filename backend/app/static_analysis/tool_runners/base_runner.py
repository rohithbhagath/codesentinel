"""
Base Tool Runner

Defines the abstract base class and interface that all static analysis tool runners must implement.
"""

from __future__ import annotations

import abc
from typing import List
from app.static_analysis.models import ToolFinding


class BaseToolRunner(abc.ABC):
    """
    Interface for integrating static analysis tools.
    Specifies image configs, execution commands, and output parsing hooks.
    """

    @property
    @abc.abstractmethod
    def tool_name(self) -> str:
        """The identifier string of this tool (e.g. 'bandit', 'semgrep')."""
        pass

    @property
    @abc.abstractmethod
    def docker_image(self) -> str:
        """Official or custom Docker image name to run."""
        pass

    @abc.abstractmethod
    def get_command(self) -> List[str]:
        """
        Build and return CLI arguments passed into the container.
        Mounted directory will always be at `/src` inside the container.
        """
        pass

    @abc.abstractmethod
    def parse_output(self, stdout: str, stderr: str) -> List[ToolFinding]:
        """
        Parse raw stdout/stderr output from the container tool run,
        mapping results to ToolFinding models.
        """
        pass
