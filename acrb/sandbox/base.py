"""Base sandbox interface and command execution contracts."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


@dataclass
class CommandResult:
    """Outcome of a shell command execution inside a sandbox."""
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: float
    timed_out: bool = False
    error: Optional[str] = None


@dataclass
class PatchResult:
    """Outcome of applying a unified git diff patch to the sandbox workspace."""
    success: bool
    hunks_applied: int = 0
    error_message: Optional[str] = None
    applied_files: List[str] = field(default_factory=list)


class BaseSandbox(ABC):
    """Abstract hermetic execution environment for running code, patches, and test suites."""

    def __init__(self, sandbox_id: str):
        self.sandbox_id = sandbox_id
        self.workspace_path: Optional[Path] = None
        self.is_active: bool = False

    @abstractmethod
    def setup(
        self,
        scenario_id: str,
        files: Dict[str, str],
        setup_commands: Optional[List[str]] = None
    ) -> Path:
        """Initializes an ephemeral isolated workspace populated with scenario files."""
        pass

    @abstractmethod
    def run_command(
        self,
        command: str,
        timeout_seconds: int = 60,
        env: Optional[Dict[str, str]] = None,
        working_dir: Optional[str] = None
    ) -> CommandResult:
        """Executes a shell command inside the sandbox."""
        pass

    @abstractmethod
    def apply_patch(self, patch_content: str) -> PatchResult:
        """Applies a unified git diff to the workspace."""
        pass

    @abstractmethod
    def read_file(self, relative_path: str) -> str:
        """Reads content of a file relative to workspace root."""
        pass

    @abstractmethod
    def write_file(self, relative_path: str, content: str) -> None:
        """Writes content to a file relative to workspace root."""
        pass

    @abstractmethod
    def cleanup(self) -> None:
        """Destroys ephemeral containers, mounts, or temporary directories."""
        pass

    def teardown(self) -> None:
        """Alias for cleanup."""
        self.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.cleanup()
