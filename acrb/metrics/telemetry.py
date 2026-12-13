"""Structured JSONL telemetry event stream logger."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class TelemetryLogger:
    """Emits structured, append-only JSONL telemetry records for auditability."""

    def __init__(self, trace_file_path: Optional[Path] = None):
        self.trace_file_path = trace_file_path
        self.events: List[Dict[str, Any]] = []
        if self.trace_file_path:
            self.trace_file_path.parent.mkdir(parents=True, exist_ok=True)

    def log_event(self, event_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Appends and persists an event record."""
        payload = {
            "event_type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **data
        }
        self.events.append(payload)

        if self.trace_file_path:
            try:
                with open(self.trace_file_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(payload) + "\n")
            except Exception as e:
                print(f"Warning: Failed to write telemetry event to {self.trace_file_path}: {e}")

        return payload

    def log_run_header(
        self,
        run_id: str,
        agent_id: str,
        scenario_id: str,
        language: str,
        trial_index: int,
        max_trials: int,
        sandbox_type: str
    ) -> Dict[str, Any]:
        return self.log_event("run_header", {
            "run_id": run_id,
            "benchmark_version": "1.0.0",
            "agent_id": agent_id,
            "scenario_id": scenario_id,
            "language": language,
            "trial_index": trial_index,
            "max_trials": max_trials,
            "sandbox_type": sandbox_type
        })

    def log_preflight_oracle(
        self,
        scenario_id: str,
        trial_index: int,
        f2p_passed: bool,
        p2p_passed: bool,
        oracle_valid: bool,
        stdout: str,
        duration_ms: float
    ) -> Dict[str, Any]:
        return self.log_event("preflight_oracle", {
            "scenario_id": scenario_id,
            "trial_index": trial_index,
            "f2p_baseline_passed": f2p_passed,
            "p2p_baseline_passed": p2p_passed,
            "oracle_valid": oracle_valid,
            "stdout_preview": stdout[:500],
            "duration_ms": duration_ms
        })

    def log_agent_step(
        self,
        scenario_id: str,
        trial_index: int,
        turn_number: int,
        tool_name: str,
        arguments: Dict[str, Any],
        exit_code: int,
        duration_ms: float,
        tokens: Dict[str, int]
    ) -> Dict[str, Any]:
        return self.log_event("agent_step", {
            "scenario_id": scenario_id,
            "trial_index": trial_index,
            "turn_number": turn_number,
            "tool_call": {
                "tool_name": tool_name,
                "arguments": arguments
            },
            "tool_result": {
                "exit_code": exit_code,
                "duration_ms": duration_ms
            },
            "tokens": tokens
        })

    def log_post_patch_oracle(
        self,
        scenario_id: str,
        trial_index: int,
        patch_applied: bool,
        f2p_passed: bool,
        p2p_passed: bool,
        regressed_tests_count: int,
        resolved: bool,
        failure_category: Optional[str],
        duration_ms: float
    ) -> Dict[str, Any]:
        return self.log_event("post_patch_oracle", {
            "scenario_id": scenario_id,
            "trial_index": trial_index,
            "patch_applied": patch_applied,
            "f2p_post_passed": f2p_passed,
            "p2p_post_passed": p2p_passed,
            "regressed_tests_count": regressed_tests_count,
            "resolved": resolved,
            "failure_category": failure_category,
            "duration_ms": duration_ms
        })

    def log_trial_summary(
        self,
        scenario_id: str,
        trial_index: int,
        resolved: bool,
        trp: float,
        net_reliability_score: float,
        turns: int,
        duration_sec: float,
        token_usage: Dict[str, int],
        cost_usd: float
    ) -> Dict[str, Any]:
        return self.log_event("trial_summary", {
            "scenario_id": scenario_id,
            "trial_index": trial_index,
            "resolved": resolved,
            "regression_penalty_trp": trp,
            "net_reliability_score": net_reliability_score,
            "total_turns": turns,
            "total_duration_sec": duration_sec,
            "token_usage": token_usage,
            "cost_usd": cost_usd
        })
