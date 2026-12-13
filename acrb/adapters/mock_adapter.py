"""Mock Agent Adapter for testing, verification, and deterministic CI execution."""

import random
import time
from pathlib import Path
from typing import Any, Dict, Optional
from acrb.adapters.base import BaseAgentAdapter
from acrb.core.models import AgentExecutionResult, ToolCallRecord


class MockAgentAdapter(BaseAgentAdapter):
    """Deterministic mock agent simulating various agent behavioral modes."""

    MODE_PERFECT = "perfect"
    MODE_FLAKY = "flaky"
    MODE_REGRESSION = "regression"
    MODE_SYNTAX_ERROR = "syntax_error"
    MODE_CORRUPT_PATCH = "corrupt_patch"
    MODE_TIMEOUT = "timeout"
    MODE_INFINITE_LOOP = "infinite_loop"
    MODE_CANNED = "canned"

    def __init__(
        self,
        mode: str = "perfect",
        config: Optional[Dict[str, Any]] = None,
        behavioral_mode: Optional[str] = None
    ):
        chosen_mode = (behavioral_mode or mode).lower()
        super().__init__(adapter_id=f"mock:{chosen_mode}", config=config)
        self.mode = chosen_mode
        self.canned_patch: Optional[str] = (config or {}).get("canned_patch")
        self.flakiness_probability: float = float((config or {}).get("flakiness_prob", 0.5))
        if self.mode.startswith("flaky:"):
            try:
                self.flakiness_probability = float(self.mode.split(":", 1)[1])
            except ValueError:
                pass
            self.mode = self.MODE_FLAKY

        self.seed: Optional[int] = (config or {}).get("seed")
        if self.seed is not None:
            random.seed(self.seed)
        self._golden_patch: Optional[str] = None
        self._regression_patch: Optional[str] = None
        self._syntax_error_patch: Optional[str] = None

    def set_scenario_patches(
        self,
        golden_patch: Optional[str] = None,
        regression_patch: Optional[str] = None,
        syntax_error_patch: Optional[str] = None
    ) -> None:
        """Injects scenario test patches for simulation."""
        self._golden_patch = golden_patch
        self._regression_patch = regression_patch
        self._syntax_error_patch = syntax_error_patch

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
        tool_calls = []

        # 1. Timeout simulation
        if self.mode == self.MODE_TIMEOUT:
            time.sleep(min(timeout_seconds + 1, 3))
            return AgentExecutionResult(
                agent_id=self.adapter_id,
                scenario_id=self.scenario_id or "unknown",
                patch="",
                exit_code=124,
                duration_seconds=time.time() - start_time,
                failure_category="FM-TIM",
                error_message="Simulated agent timeout."
            )

        # 2. Infinite tool loop simulation
        if self.mode == self.MODE_INFINITE_LOOP:
            for turn in range(max_turns):
                tool_calls.append(
                    ToolCallRecord(
                        tool_name="read_file",
                        arguments={"path": "src/main.py"},
                        output="Looping...",
                        exit_code=0,
                        duration_ms=5.0
                    )
                )
            return AgentExecutionResult(
                agent_id=self.adapter_id,
                scenario_id=self.scenario_id or "unknown",
                patch="",
                tool_calls=tool_calls,
                exit_code=1,
                duration_seconds=time.time() - start_time,
                turns_taken=max_turns,
                prompt_tokens=max_turns * 150,
                completion_tokens=max_turns * 50,
                total_tokens=max_turns * 200,
                failure_category="FM-LOP",
                error_message="Agent exceeded max turns in tool execution loop."
            )

        # Simulate standard tool calls
        tool_calls.append(
            ToolCallRecord(
                tool_name="read_file",
                arguments={"path": "README.md"},
                output="File content preview.",
                exit_code=0,
                duration_ms=10.0
            )
        )

        patch = ""
        failure_category = None

        if self.mode == self.MODE_PERFECT:
            patch = self._golden_patch or self.canned_patch or ""
        elif self.mode == self.MODE_REGRESSION:
            patch = self._regression_patch or self.canned_patch or ""
            failure_category = "FM-REG"
        elif self.mode == self.MODE_SYNTAX_ERROR:
            patch = self._syntax_error_patch or "--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,1 @@\n-def valid():\n+def invalid(:\n"
            failure_category = "FM-SYN"
        elif self.mode == self.MODE_CORRUPT_PATCH:
            patch = "MALFORMED PATCH HEADER\n@@ NOT A VALID DIFF @@"
            failure_category = "FM-PAT"
        elif self.mode == self.MODE_FLAKY:
            # Deterministic or random flip based on probability
            if random.random() < self.flakiness_probability:
                patch = self._golden_patch or self.canned_patch or "diff --git a/test b/test\n"
            else:
                patch = ""
                failure_category = "FM-FLK"
        elif self.mode == self.MODE_CANNED:
            patch = self.canned_patch or ""

        duration = time.time() - start_time
        return AgentExecutionResult(
            agent_id=self.adapter_id,
            scenario_id=self.scenario_id or "unknown",
            patch=patch,
            tool_calls=tool_calls,
            exit_code=0 if patch else 1,
            duration_seconds=duration,
            turns_taken=len(tool_calls),
            prompt_tokens=1200,
            completion_tokens=350,
            total_tokens=1550,
            total_cost_usd=0.005,
            failure_category=failure_category
        )

    def extract_patch(self, workspace_path: Path) -> str:
        return self._golden_patch or ""

    def teardown(self) -> None:
        pass
