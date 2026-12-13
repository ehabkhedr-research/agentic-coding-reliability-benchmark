"""Unit tests for ACRB Pydantic models and schemas."""

import pytest
from acrb.core.models import (
    AgentExecutionResult,
    BenchmarkScorecard,
    OracleSpec,
    RunConfig,
    ScenarioSummary,
    TaskScenario,
    ToolCallRecord,
    TrialResult,
)


def test_oracle_spec_defaults():
    spec = OracleSpec(test_command="pytest tests/")
    assert spec.test_command == "pytest tests/"
    assert spec.expected_exit_code == 0
    assert spec.timeout_seconds == 60


def test_task_scenario_creation():
    scenario = TaskScenario(
        id="test-scenario-01",
        name="Test Scenario",
        language="python",
        problem_statement="Fix the bug",
        f2p_oracle=OracleSpec(test_command="pytest f2p.py"),
        p2p_oracle=OracleSpec(test_command="pytest p2p.py"),
    )
    assert scenario.id == "test-scenario-01"
    assert scenario.difficulty == "medium"
    assert scenario.category == "bug_fix"
    assert scenario.timeouts["setup_seconds"] == 60


def test_tool_call_record():
    record = ToolCallRecord(
        tool_name="read_file",
        arguments={"path": "main.py"},
        output="content",
        duration_ms=45.2,
    )
    assert record.tool_name == "read_file"
    assert record.arguments["path"] == "main.py"
    assert record.timestamp is not None


def test_run_config_validation():
    config = RunConfig(agent_id="mock:perfect", num_trials=5)
    assert config.num_trials == 5
    assert config.sandbox_type == "auto"

    with pytest.raises(Exception):
        RunConfig(num_trials=0)  # ge=1

    with pytest.raises(Exception):
        RunConfig(num_trials=20)  # le=10


def test_benchmark_scorecard_serialization():
    card = BenchmarkScorecard(
        run_id="run_123",
        agent_id="test_agent",
        total_scenarios=2,
        total_trials=6,
        k=3,
        pass_k_rate=1.0,
        net_reliability_score=1.0,
    )
    json_data = card.model_dump_json()
    assert "run_123" in json_data
    assert "test_agent" in json_data

    restored = BenchmarkScorecard.model_validate_json(json_data)
    assert restored.run_id == card.run_id
    assert restored.k == 3
