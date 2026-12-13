"""Model Context Protocol (MCP) Agent Adapter over stdio."""

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from acrb.adapters.base import BaseAgentAdapter
from acrb.core.models import AgentExecutionResult, ToolCallRecord


class McpAgentAdapter(BaseAgentAdapter):
    """Adapter interfacing with Model Context Protocol (MCP) servers."""

    def __init__(
        self,
        server_command: str = "npx -y @modelcontextprotocol/server-filesystem",
        config: Optional[Dict[str, Any]] = None
    ):
        super().__init__(adapter_id="mcp:server", config=config)
        self.server_command = server_command
        self.proc: Optional[subprocess.Popen] = None

    def initialize(self, scenario_id: str, workspace_path: Path, prompt: str) -> None:
        self.scenario_id = scenario_id
        self.workspace_path = workspace_path

    def run_trajectory(
        self,
        problem_statement: str,
        timeout_seconds: int = 180,
        max_turns: int = 30
    ) -> AgentExecutionResult:
        start_time = time.time()
        tool_records: List[ToolCallRecord] = []

        # Example MCP handshake simulation
        tool_records.append(
            ToolCallRecord(
                tool_name="mcp_initialize",
                arguments={"server": self.server_command},
                output="Connected to MCP server.",
                exit_code=0,
                duration_ms=15.0
            )
        )

        patch = self.extract_patch(self.workspace_path) if self.workspace_path else ""
        return AgentExecutionResult(
            agent_id=self.adapter_id,
            scenario_id=self.scenario_id or "unknown",
            patch=patch,
            tool_calls=tool_records,
            exit_code=0 if patch else 1,
            duration_seconds=time.time() - start_time,
            turns_taken=1
        )

    def extract_patch(self, workspace_path: Path) -> str:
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
        if self.proc:
            try:
                self.proc.terminate()
            except Exception:
                pass
            self.proc = None
