"""
Docker Sandbox Execution

Runs static analysis tool commands inside isolated Docker containers with no network access
and mounts host source code as read-only.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from typing import List, Tuple

logger = logging.getLogger(__name__)


class DockerSandbox:
    """
    Orchestrates command executions inside isolated containers using the host Docker client.
    Enforces --network none and :ro volume mounts.
    """

    def __init__(self, docker_bin: str = "docker") -> None:
        self.docker_bin = docker_bin

    def is_available(self) -> bool:
        """
        Verify if the docker CLI command is accessible.
        """
        return shutil.which(self.docker_bin) is not None

    async def run(
        self,
        image_name: str,
        command_args: List[str],
        host_src_dir: str,
        timeout_seconds: int = 180,
    ) -> Tuple[int, str, str]:
        """
        Execute a containerized command on the given directory.

        Args:
            image_name:      The Docker image (e.g., 'semgrep/semgrep')
            command_args:    Arguments passed to the tool inside the container
            host_src_dir:    The host directory containing source files to mount
            timeout_seconds: Hard execution timeout in seconds

        Returns:
            Tuple of (exit_code, stdout, stderr)
        """
        if not self.is_available():
            logger.warning("Docker CLI executable was not found. Sandbox runs will fail.")
            return -1, "", "Docker CLI not found on host PATH."

        # Map host path to absolute path
        abs_host_src_dir = os.path.abspath(host_src_dir)
        if not os.path.isdir(abs_host_src_dir):
            return -1, "", f"Mount directory does not exist or is not a folder: {abs_host_src_dir}"

        # Docker run flags:
        # --rm: deletes container on finish
        # --network none: disables container internet access
        # -v {abs_path}:/src:ro: mounts source folder read-only to /src
        # -w /src: runs from /src working directory inside the container
        docker_args = [
            "run",
            "--rm",
            "--network", "none",
            "-v", f"{abs_host_src_dir}:/src:ro",
            "-w", "/src",
            image_name,
        ] + command_args

        try:
            logger.info(f"Spawning container: {self.docker_bin} {' '.join(docker_args)}")
            proc = await asyncio.create_subprocess_exec(
                self.docker_bin,
                *docker_args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout_bytes, stderr_bytes = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=timeout_seconds,
                )
                exit_code = proc.returncode if proc.returncode is not None else -1
                stdout = stdout_bytes.decode("utf-8", errors="replace")
                stderr = stderr_bytes.decode("utf-8", errors="replace")
                return exit_code, stdout, stderr

            except asyncio.TimeoutError:
                logger.error(f"Container execution timed out after {timeout_seconds}s. Killing process.")
                try:
                    proc.kill()
                    await proc.wait()
                except Exception as ex:
                    logger.error(f"Failed to kill timed out container process: {ex}")
                return -1, "", f"Execution timeout exceeded ({timeout_seconds} seconds)."

        except Exception as e:
            logger.error(f"Failed to run subprocess: {e}")
            return -1, "", f"Subprocess creation error: {str(e)}"
