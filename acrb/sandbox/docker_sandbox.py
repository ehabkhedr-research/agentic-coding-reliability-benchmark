"""Ephemeral Docker micro-sandbox implementation with strict containment boundaries."""

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional
from acrb.sandbox.base import BaseSandbox, CommandResult, PatchResult
from acrb.sandbox.security import sanitize_environment


class DockerSandbox(BaseSandbox):
    """Hermetic containerized micro-sandbox using Docker."""

    DEFAULT_IMAGE = "python:3.11-slim"

    def __init__(self, sandbox_id: str, image_name: Optional[str] = None):
        super().__init__(sandbox_id)
        self.image_name = image_name or self.DEFAULT_IMAGE
        self.container_name = f"acrb_{sandbox_id}_{int(time.time())}"
        self._host_temp_dir: Optional[str] = None

    @classmethod
    def is_docker_available(cls) -> bool:
        """Returns True if the Docker CLI and daemon are reachable."""
        try:
            res = subprocess.run(
                ["docker", "info"],
                capture_output=True,
                timeout=3,
                check=False
            )
            return res.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired, subprocess.SubprocessError):
            return False

    def setup(
        self,
        scenario_id: str,
        files: Dict[str, str],
        setup_commands: Optional[List[str]] = None
    ) -> Path:
        """Creates host volume mount, populates files, and boots ephemeral container."""
        if not self.is_docker_available():
            raise RuntimeError("Docker daemon is not reachable or docker CLI is missing.")

        self._host_temp_dir = tempfile.mkdtemp(prefix=f"acrb_docker_{scenario_id}_")
        self.workspace_path = Path(self._host_temp_dir).resolve()

        # Write scenario files into workspace
        for rel_path, content in files.items():
            full_path = self.workspace_path / rel_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")

        # Start ephemeral Docker container
        docker_cmd = [
            "docker", "run", "-d",
            "--name", self.container_name,
            "-v", f"{self.workspace_path}:/workspace:rw",
            "-w", "/workspace",
            "--network", "none",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=256m",
            "--memory", "4g",
            "--cpus", "2.0",
            self.image_name,
            "tail", "-f", "/dev/null"
        ]

        start_proc = subprocess.run(docker_cmd, capture_output=True, text=True, timeout=30)
        if start_proc.returncode != 0:
            self.cleanup()
            raise RuntimeError(f"Failed to start Docker sandbox container: {start_proc.stderr}")

        # Run setup commands if any
        if setup_commands:
            for cmd in setup_commands:
                res = self.run_command(cmd, timeout_seconds=60)
                if res.exit_code != 0:
                    print(f"Warning: Setup command failed in Docker sandbox: {cmd}")

        self.is_active = True
        return self.workspace_path

    def run_command(
        self,
        command: str,
        timeout_seconds: int = 60,
        env: Optional[Dict[str, str]] = None,
        working_dir: Optional[str] = None
    ) -> CommandResult:
        """Executes a shell command inside the Docker container."""
        if not self.is_active:
            return CommandResult(
                exit_code=-1,
                stdout="",
                stderr="Docker sandbox is not active.",
                duration_ms=0.0,
                error="ContainerNotActive"
            )

        docker_exec = [
            "docker", "exec",
            "-w", working_dir or "/workspace",
            self.container_name,
            "/bin/sh", "-c", command
        ]

        start_time = time.time()
        try:
            proc = subprocess.run(
                docker_exec,
                capture_output=True,
                text=True,
                timeout=timeout_seconds
            )
            duration_ms = (time.time() - start_time) * 1000.0
            return CommandResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                duration_ms=duration_ms
            )
        except subprocess.TimeoutExpired:
            duration_ms = (time.time() - start_time) * 1000.0
            # Kill container process
            subprocess.run(["docker", "kill", self.container_name], capture_output=True)
            return CommandResult(
                exit_code=124,
                stdout="",
                stderr=f"Command timed out after {timeout_seconds}s in Docker sandbox.",
                duration_ms=duration_ms,
                timed_out=True,
                error="TimeoutExpired"
            )
        except Exception as exc:
            duration_ms = (time.time() - start_time) * 1000.0
            return CommandResult(
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=duration_ms,
                error=type(exc).__name__
            )

    def apply_patch(self, patch_content: str) -> PatchResult:
        """Applies patch inside container workspace."""
        if not patch_content or not patch_content.strip():
            return PatchResult(success=False, hunks_applied=0, error_message="Empty patch.")

        hunks = patch_content.count("@@ -") or 1
        cmd = f"git apply --whitespace=nowarn - << 'EOF'\n{patch_content}\nEOF"
        res = self.run_command(cmd, timeout_seconds=15)
        if res.exit_code == 0:
            return PatchResult(success=True, hunks_applied=hunks)

        # Fallback to local patch on mounted volume
        if self.workspace_path:
            try:
                proc = subprocess.run(
                    ["git", "apply", "--whitespace=nowarn", "-"],
                    input=patch_content,
                    text=True,
                    cwd=str(self.workspace_path),
                    capture_output=True,
                    timeout=15
                )
                if proc.returncode == 0:
                    return PatchResult(success=True, hunks_applied=hunks)
            except Exception:
                pass

        return PatchResult(
            success=False,
            hunks_applied=0,
            error_message=res.stderr or "Patch application failed."
        )

    def read_file(self, relative_path: str) -> str:
        if not self.workspace_path:
            raise FileNotFoundError("Workspace not initialized.")
        return (self.workspace_path / relative_path).read_text(encoding="utf-8")

    def write_file(self, relative_path: str, content: str) -> None:
        if not self.workspace_path:
            raise FileNotFoundError("Workspace not initialized.")
        target = self.workspace_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def cleanup(self) -> None:
        """Stops and removes the container and deletes host temp dir."""
        self.is_active = False
        try:
            subprocess.run(
                ["docker", "rm", "-f", self.container_name],
                capture_output=True,
                timeout=10,
                check=False
            )
        except Exception:
            pass

        if self._host_temp_dir and os.path.exists(self._host_temp_dir):
            try:
                shutil.rmtree(self._host_temp_dir, ignore_errors=True)
            except Exception:
                pass
        self._host_temp_dir = None
        self.workspace_path = None
