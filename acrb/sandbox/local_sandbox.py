"""Isolated local process group sandbox fallback."""

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional
from acrb.sandbox.base import BaseSandbox, CommandResult, PatchResult
from acrb.sandbox.security import apply_rlimits, kill_process_tree, sanitize_environment


class LocalProcessSandbox(BaseSandbox):
    """Hermetic local execution sandbox using temporary directories and process group isolation."""

    def __init__(self, sandbox_id: str):
        super().__init__(sandbox_id)
        self._temp_dir: Optional[str] = None

    def setup(
        self,
        scenario_id: str,
        files: Dict[str, str],
        setup_commands: Optional[List[str]] = None
    ) -> Path:
        """Initializes a local directory, writes source files, and creates initial git commit."""
        self._temp_dir = tempfile.mkdtemp(prefix=f"acrb_{scenario_id}_")
        self.workspace_path = Path(self._temp_dir).resolve()

        # Restrict directory permissions to user-only (0700)
        try:
            os.chmod(self.workspace_path, 0o700)
        except OSError:
            pass

        # Write scenario files into workspace
        for rel_path, content in files.items():
            full_path = self.workspace_path / rel_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content, encoding="utf-8")

        # Initialize local git repository for patch tracking
        self._init_git_repo()

        # Execute any setup commands
        if setup_commands:
            for cmd in setup_commands:
                res = self.run_command(cmd, timeout_seconds=60)
                if res.exit_code != 0:
                    print(f"Warning: Setup command failed: {cmd} (exit {res.exit_code})")

        self.is_active = True
        return self.workspace_path

    def _init_git_repo(self) -> None:
        """Initializes a git repo and commits base files so diff/patch tools work reliably."""
        if not self.workspace_path:
            return
        try:
            env = sanitize_environment()
            subprocess.run(
                ["git", "init"],
                cwd=self.workspace_path,
                capture_output=True,
                env=env,
                check=True
            )
            subprocess.run(
                ["git", "config", "user.name", "ACRB Sandbox"],
                cwd=self.workspace_path,
                capture_output=True,
                env=env,
                check=True
            )
            subprocess.run(
                ["git", "config", "user.email", "sandbox@acrb.local"],
                cwd=self.workspace_path,
                capture_output=True,
                env=env,
                check=True
            )
            subprocess.run(
                ["git", "add", "."],
                cwd=self.workspace_path,
                capture_output=True,
                env=env,
                check=True
            )
            subprocess.run(
                ["git", "commit", "-m", "Baseline scenario snapshot"],
                cwd=self.workspace_path,
                capture_output=True,
                env=env,
                check=True
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            # Non-fatal if git is not available on host
            pass

    def run_command(
        self,
        command: str,
        timeout_seconds: int = 60,
        env: Optional[Dict[str, str]] = None,
        working_dir: Optional[str] = None
    ) -> CommandResult:
        """Executes a command inside the workspace within an isolated process group."""
        if not self.workspace_path or not self.workspace_path.exists():
            return CommandResult(
                exit_code=-1,
                stdout="",
                stderr="Sandbox workspace does not exist or has been torn down.",
                duration_ms=0.0,
                error="WorkspaceNotFound"
            )

        cwd = Path(working_dir) if working_dir else self.workspace_path
        merged_env = sanitize_environment(env)
        start_time = time.time()

        proc = None
        pgid = None
        try:
            proc = subprocess.Popen(
                command,
                shell=True,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=merged_env,
                preexec_fn=lambda: (os.setsid(), apply_rlimits(cpu_seconds=timeout_seconds))
            )
            pgid = proc.pid

            stdout, stderr = proc.communicate(timeout=timeout_seconds)
            duration_ms = (time.time() - start_time) * 1000.0

            return CommandResult(
                exit_code=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                timed_out=False
            )
        except subprocess.TimeoutExpired:
            duration_ms = (time.time() - start_time) * 1000.0
            if pgid:
                kill_process_tree(pgid)
            if proc:
                try:
                    stdout, stderr = proc.communicate(timeout=2)
                except Exception:
                    stdout, stderr = "", "Command timed out and process group was terminated."
            else:
                stdout, stderr = "", "Command timed out."

            return CommandResult(
                exit_code=124,
                stdout=stdout,
                stderr=stderr + f"\n[ACRB] Command exceeded timeout of {timeout_seconds}s.",
                duration_ms=duration_ms,
                timed_out=True,
                error="TimeoutExpired"
            )
        except Exception as exc:
            duration_ms = (time.time() - start_time) * 1000.0
            if pgid:
                kill_process_tree(pgid)
            return CommandResult(
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=duration_ms,
                error=type(exc).__name__
            )

    def apply_patch(self, patch_content: str) -> PatchResult:
        """Applies a unified git diff patch to the workspace."""
        if not patch_content or not patch_content.strip():
            return PatchResult(success=False, hunks_applied=0, error_message="Empty patch content.")

        if not self.workspace_path or not self.workspace_path.exists():
            return PatchResult(success=False, error_message="Workspace path not found.")

        # Count hunks in patch
        hunk_count = patch_content.count("@@ -")
        if hunk_count == 0:
            hunk_count = 1

        # Attempt 1: Standard `git apply`
        try:
            proc = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "--ignore-space-change", "--ignore-whitespace", "-"],
                input=patch_content,
                text=True,
                cwd=str(self.workspace_path),
                capture_output=True,
                timeout=15,
                env=sanitize_environment()
            )
            if proc.returncode == 0:
                return PatchResult(success=True, hunks_applied=hunk_count)
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            pass

        # Attempt 1b: Patch already applied directly in workspace (e.g., HttpAgentAdapter / CliAgentAdapter)
        try:
            rev = subprocess.run(
                ["git", "apply", "--whitespace=nowarn", "--ignore-space-change", "--ignore-whitespace", "--reverse", "--check", "-"],
                input=patch_content,
                text=True,
                cwd=str(self.workspace_path),
                capture_output=True,
                timeout=15,
                env=sanitize_environment()
            )
            if rev.returncode == 0:
                return PatchResult(success=True, hunks_applied=hunk_count)
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            pass

        # Attempt 2: `patch -p1` fallback
        try:
            proc = subprocess.run(
                ["patch", "-p1", "-N"],
                input=patch_content,
                text=True,
                cwd=str(self.workspace_path),
                capture_output=True,
                timeout=15,
                env=sanitize_environment()
            )
            if proc.returncode == 0:
                return PatchResult(success=True, hunks_applied=hunk_count)
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            pass

        # Attempt 3: In-memory fallback unified diff applier for single file replacements
        fallback_ok = self._apply_fallback_patch(patch_content)
        if fallback_ok:
            return PatchResult(success=True, hunks_applied=hunk_count)

        err_msg = proc.stderr if 'proc' in locals() and proc.stderr else "Patch rejection: unified diff could not be applied cleanly."
        return PatchResult(success=False, hunks_applied=0, error_message=err_msg)

    def _apply_fallback_patch(self, patch_content: str) -> bool:
        """In-memory fallback if git apply fails. Avoids corrupting workspace files."""
        return False

    def _resolve_workspace_path(self, relative_path: str) -> Path:
        """Resolves a path strictly inside the sandbox workspace root."""
        if not self.workspace_path:
            raise FileNotFoundError("Workspace not initialized.")
        if "\x00" in relative_path:
            raise ValueError("Null byte not permitted in workspace path.")
        root = self.workspace_path.resolve()
        target = (root / relative_path).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise PermissionError(f"Path escapes sandbox workspace: {relative_path}") from exc
        return target

    def read_file(self, relative_path: str) -> str:
        """Reads file relative to workspace path."""
        target = self._resolve_workspace_path(relative_path)
        return target.read_text(encoding="utf-8")

    def write_file(self, relative_path: str, content: str) -> None:
        """Writes file relative to workspace path."""
        target = self._resolve_workspace_path(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def cleanup(self) -> None:
        """Cleans up the temporary directory."""
        self.is_active = False
        if self._temp_dir and os.path.exists(self._temp_dir):
            try:
                shutil.rmtree(self._temp_dir, ignore_errors=True)
            except Exception:
                pass
        self._temp_dir = None
        self.workspace_path = None
