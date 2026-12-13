"""Base Agent Adapter protocol definition."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional
from acrb.core.models import AgentExecutionResult, ToolCallRecord


class BaseAgentAdapter(ABC):
    """Abstract interface bridging external coding agents to ACRB."""

    def __init__(self, adapter_id: str, config: Optional[Dict[str, Any]] = None):
        self.adapter_id = adapter_id
        self.config = config or {}
        self.workspace_path: Optional[Path] = None
        self.scenario_id: Optional[str] = None

    @abstractmethod
    def initialize(self, scenario_id: str, workspace_path: Path, prompt: str) -> None:
        """Initializes adapter for a specific scenario workspace."""
        self.scenario_id = scenario_id
        self.workspace_path = workspace_path

    @abstractmethod
    def run_trajectory(
        self,
        problem_statement: str,
        timeout_seconds: int = 180,
        max_turns: int = 30
    ) -> AgentExecutionResult:
        """Executes the agentic trajectory, returning the resulting patch and telemetry."""
        pass

    @abstractmethod
    def extract_patch(self, workspace_path: Path) -> str:
        """Extracts the git diff produced in the workspace."""
        pass

    @abstractmethod
    def teardown(self) -> None:
        """Releases all connections, processes, or temporary resources."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.teardown()
