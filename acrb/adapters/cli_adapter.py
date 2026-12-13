"""CLI Agent Adapter driving command-line agents (Aider, Claude Code, Gemini CLI)."""

import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from acrb.adapters.base import BaseAgentAdapter
from acrb.core.models import AgentExecutionResult, ToolCallRecord
from acrb.sandbox.security import sanitize_environment


class CliAgentAdapter(BaseAgentAdapter):
    """Executes a CLI coding agent as a subprocess within the scenario workspace."""

    def __init__(self, binary: str = "aider", config: Optional[Dict[str, Any]] = None):
        super().__init__(adapter_id=f"cli:{binary}", config=config)
        self.binary = binary
        self.extra_flags: List[str] = (config or {}).get("flags", [])

    def initialize(self, scenario_id: str, workspace_path: Path, prompt: str) -> None:
        self.scenario_id = scenario_id
        self.workspace_path = workspace_path

    def run_trajectory(
        self,
        problem_statement: str,
        timeout_seconds: int = 180,
        max_turns: int = 30
    ) -> AgentExecutionResult:
        if not self.workspace_path:
            raise RuntimeError("Workspace not initialized.")

        start_time = time.time()
        tool_records: List[ToolCallRecord] = []

        # Construct CLI invocation arguments
        cmd = [self.binary] + self.extra_flags
        if self.binary == "aider":
            cmd += ["--yes", "--no-auto-commits", "--message", problem_statement]
        elif self.binary in ("claude", "claude-code"):
            cmd += ["--print", "-p", problem_statement]
        elif self.binary in ("gemini", "gemini-cli"):
            cmd += ["--prompt", problem_statement]
        else:
            cmd += [problem_statement]

        env = sanitize_environment(os.environ)

        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.workspace_path),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=env
            )
            duration = time.time() - start_time
            patch = self.extract_patch(self.workspace_path)

            tool_records.append(
                ToolCallRecord(
                    tool_name=self.binary,
                    arguments={"command": " ".join(cmd)},
                    output=proc.stdout[:2000],
                    exit_code=proc.returncode,
                    duration_ms=duration * 1000.0
                )
            )

            return AgentExecutionResult(
                agent_id=self.adapter_id,
                scenario_id=self.scenario_id or "unknown",
                patch=patch,
                tool_calls=tool_records,
                exit_code=proc.returncode,
                duration_seconds=duration,
                turns_taken=1,
                metadata={"stdout_len": len(proc.stdout), "stderr_len": len(proc.stderr)}
            )
        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            return AgentExecutionResult(
                agent_id=self.adapter_id,
                scenario_id=self.scenario_id or "unknown",
                patch="",
                exit_code=124,
                duration_seconds=duration,
                failure_category="FM-TIM",
                error_message=f"CLI agent {self.binary} timed out after {timeout_seconds}s."
            )
        except FileNotFoundError:
            duration = time.time() - start_time
            return AgentExecutionResult(
                agent_id=self.adapter_id,
                scenario_id=self.scenario_id or "unknown",
                patch="",
                exit_code=-1,
                duration_seconds=duration,
                failure_category="FM-ENV",
                error_message=f"CLI binary '{self.binary}' not found on system PATH."
            )

    def extract_patch(self, workspace_path: Path) -> str:
        """Extracts git diff HEAD from workspace."""
        try:
            res = subprocess.run(
                ["git", "diff", "HEAD"],
                cwd=str(workspace_path),
                capture_output=True,
                text=True,
                check=False
            )
            return res.stdout
        except Exception:
            return ""

    def teardown(self) -> None:
        pass
