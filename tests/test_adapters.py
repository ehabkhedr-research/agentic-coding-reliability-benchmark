"""Comprehensive unit tests for agent adapters (Mock, CLI, HTTP, MCP, Factory)."""

import os
from pathlib import Path
import subprocess
from unittest.mock import MagicMock, patch
import pytest

from acrb.adapters.base import BaseAgentAdapter
from acrb.adapters.cli_adapter import CliAgentAdapter
from acrb.adapters.factory import create_adapter
from acrb.adapters.http_adapter import HttpAgentAdapter
from acrb.adapters.mcp_adapter import McpAgentAdapter
from acrb.adapters.mock_adapter import MockAgentAdapter
from acrb.core.models import AgentExecutionResult


# =========================================================================
# Mock Agent Adapter Tests
# =========================================================================

def test_mock_adapter_perfect():
    adapter = create_adapter("mock:perfect")
    assert isinstance(adapter, MockAgentAdapter)
    adapter.set_scenario_patches(
        golden_patch="--- a/fix.py\n+++ b/fix.py\n",
        regression_patch="--- a/reg.py\n+++ b/reg.py\n",
    )
    adapter.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res = adapter.run_trajectory(problem_statement="fix")
    assert res.patch == "--- a/fix.py\n+++ b/fix.py\n"
    assert res.exit_code == 0
    assert len(res.tool_calls) > 0
    assert res.failure_category is None


def test_mock_adapter_regression():
    adapter = create_adapter("mock:regression")
    assert isinstance(adapter, MockAgentAdapter)
    adapter.set_scenario_patches(
        golden_patch="golden",
        regression_patch="regressive",
    )
    adapter.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res = adapter.run_trajectory(problem_statement="fix")
    assert res.patch == "regressive"
    assert res.failure_category == "FM-REG"


def test_mock_adapter_syntax_error():
    adapter = create_adapter("mock:syntax_error")
    adapter.set_scenario_patches(
        golden_patch="golden",
        syntax_error_patch="def syntax error ::: invalid",
    )
    adapter.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res = adapter.run_trajectory(problem_statement="fix")
    assert "syntax error" in res.patch
    assert res.failure_category == "FM-SYN"


def test_mock_adapter_corrupt_patch():
    adapter = create_adapter("mock:corrupt_patch")
    adapter.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res = adapter.run_trajectory(problem_statement="fix")
    assert "MALFORMED" in res.patch
    assert res.failure_category == "FM-PAT"


def test_mock_adapter_flaky_modes():
    # Flaky with probability 1.0 -> always passes
    adapter_pass = create_adapter("mock:flaky:1.0")
    adapter_pass.set_scenario_patches(golden_patch="gold")
    adapter_pass.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res_pass = adapter_pass.run_trajectory(problem_statement="fix")
    assert res_pass.patch == "gold"
    assert res_pass.failure_category is None

    # Flaky with probability 0.0 -> always fails
    adapter_fail = create_adapter("mock:flaky:0.0")
    adapter_fail.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res_fail = adapter_fail.run_trajectory(problem_statement="fix")
    assert res_fail.patch == ""
    assert res_fail.failure_category == "FM-FLK"


def test_mock_adapter_timeout_mode():
    adapter = create_adapter("mock:timeout")
    adapter.initialize(scenario_id="s1", workspace_path=Path("/tmp"), prompt="fix")
    res = adapter.run_trajectory(problem_statement="fix")
    assert res.exit_code == 124
    assert res.failure_category == "FM-TIM"
    assert "timeout" in res.error_message.lower()


def test_mock_adapter_teardown_and_patch_extraction(tmp_path):
    adapter = MockAgentAdapter(behavioral_mode="perfect")
    adapter.teardown()  # Should not raise

    # Test extract patch fallback
    p = adapter.extract_patch(tmp_path)
    assert p == ""


# =========================================================================
# CLI Agent Adapter Tests
# =========================================================================

def test_cli_adapter_command_construction(tmp_path):
    adapter = CliAgentAdapter(binary="aider", config={"flags": ["--dark-mode"]})
    adapter.initialize(scenario_id="cli-01", workspace_path=tmp_path, prompt="Fix bug")

    with patch("subprocess.run") as mock_subproc, \
         patch.object(CliAgentAdapter, "extract_patch", return_value="diff --git a/f b/f"):

        mock_subproc.return_value = MagicMock(returncode=0, stdout="Aider finished", stderr="")

        res = adapter.run_trajectory(problem_statement="Fix bug", timeout_seconds=60)
        assert res.exit_code == 0
        assert res.patch == "diff --git a/f b/f"
        assert len(res.tool_calls) == 1

        called_cmd = mock_subproc.call_args[0][0]
        assert "aider" in called_cmd
        assert "--dark-mode" in called_cmd
        assert "--yes" in called_cmd
        assert "--no-auto-commits" in called_cmd


def test_cli_adapter_timeout_handling(tmp_path):
    adapter = CliAgentAdapter(binary="claude")
    adapter.initialize(scenario_id="cli-02", workspace_path=tmp_path, prompt="Fix bug")

    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=10)):
        res = adapter.run_trajectory(problem_statement="Fix bug", timeout_seconds=10)
        assert res.exit_code == 124
        assert res.failure_category == "FM-TIM"
        assert "timed out" in res.error_message


def test_cli_adapter_file_not_found(tmp_path):
    adapter = CliAgentAdapter(binary="nonexistent_binary_xyz")
    adapter.initialize(scenario_id="cli-03", workspace_path=tmp_path, prompt="Fix bug")

    res = adapter.run_trajectory(problem_statement="Fix bug")
    assert res.exit_code == -1
    assert res.failure_category == "FM-ENV"


# =========================================================================
# HTTP Agent Adapter Tests
# =========================================================================

def test_http_adapter_react_loop_finish(tmp_path):
    adapter = HttpAgentAdapter(endpoint_url="http://fake-llm/v1", model="gpt-4o", api_key="test_key")
    adapter.initialize(scenario_id="http-01", workspace_path=tmp_path, prompt="Fix query")

    # Mock LLM response signaling finish_task tool call
    fake_response_data = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": "I have solved it.\n```tool_call\n{\"tool\": \"finish_task\", \"args\": {\"summary\": \"Fixed bug\"}}\n```"
                }
            }
        ],
        "usage": {
            "prompt_tokens": 120,
            "completion_tokens": 40,
            "total_tokens": 160
        }
    }

    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = fake_response_data

    with patch("requests.post", return_value=mock_resp), \
         patch.object(HttpAgentAdapter, "extract_patch", return_value="patch content"):

        res = adapter.run_trajectory(problem_statement="Fix query", timeout_seconds=30, max_turns=5)
        assert res.exit_code == 0
        assert res.patch == "patch content"
        assert res.turns_taken == 1
        assert res.total_tokens == 160


def test_http_adapter_tool_dispatch(tmp_path):
    adapter = HttpAgentAdapter(endpoint_url="http://fake-llm/v1")
    adapter.initialize(scenario_id="http-02", workspace_path=tmp_path, prompt="Fix")

    # 1. Write file
    res_write = adapter.dispatch_tool("write_file", {"path": "test.txt", "content": "hello world"})
    assert "Successfully written" in res_write
    assert (tmp_path / "test.txt").read_text() == "hello world"

    # 2. Read file
    res_read = adapter.dispatch_tool("read_file", {"path": "test.txt"})
    assert "hello world" in res_read

    # 3. List directory
    res_list = adapter.dispatch_tool("list_directory", {"path": "."})
    assert "test.txt" in res_list

    # 4. Run command
    res_cmd = adapter.dispatch_tool("run_command", {"command": "python -c 'print(40 + 2)'"})
    assert "42" in res_cmd

    # 5. Unknown tool
    res_unknown = adapter.dispatch_tool("nonexistent_tool", {})
    assert "Error: Unknown tool" in res_unknown


# =========================================================================
# MCP Agent Adapter Tests
# =========================================================================

def test_mcp_adapter_lifecycle(tmp_path):
    adapter = McpAgentAdapter(server_command="echo mcp")
    adapter.initialize(scenario_id="mcp-01", workspace_path=tmp_path, prompt="Fix")

    with patch.object(McpAgentAdapter, "extract_patch", return_value="mcp_patch"):
        res = adapter.run_trajectory(problem_statement="Fix")
        assert res.patch == "mcp_patch"
        assert res.exit_code == 0
        assert len(res.tool_calls) == 1
        assert res.tool_calls[0].tool_name == "mcp_initialize"

    adapter.teardown()
    assert adapter.proc is None


# =========================================================================
# Adapter Factory Tests
# =========================================================================

def test_adapter_factory():
    # Mock variants
    assert isinstance(create_adapter("mock:perfect"), MockAgentAdapter)
    assert isinstance(create_adapter("mock:regression"), MockAgentAdapter)
    assert isinstance(create_adapter("mock:flaky:0.5"), MockAgentAdapter)

    # CLI variants
    assert isinstance(create_adapter("cli:aider"), CliAgentAdapter)
    assert isinstance(create_adapter("cli:claude"), CliAgentAdapter)

    # HTTP variants
    assert isinstance(create_adapter("http:http://localhost:8000"), HttpAgentAdapter)
    model_adapter = create_adapter("http:google/gemini-3-flash-preview")
    assert isinstance(model_adapter, HttpAgentAdapter)
    assert model_adapter.model == "google/gemini-3-flash-preview"

    # MCP variants
    assert isinstance(create_adapter("mcp:server"), McpAgentAdapter)

    # Unknown
    with pytest.raises(ValueError, match="Unknown agent specification format"):
        create_adapter("unsupported_protocol:something")


def test_http_adapter_env_resolution_and_kaggle_proxy(monkeypatch):
    monkeypatch.setenv("MODEL_PROXY_URL", "https://mp-staging.kaggle.net/models")
    monkeypatch.setenv("MODEL_PROXY_API_KEY", "proxy-secret")
    monkeypatch.setenv("ACRB_TEMPERATURE", "0.35")

    adapter = HttpAgentAdapter(model="google/gemini-3-flash-preview")
    assert adapter.endpoint_url == "https://mp-staging.kaggle.net/models/openapi/chat/completions"
    assert adapter.api_key == "proxy-secret"
    assert adapter.temperature == 0.35


def test_http_adapter_error_and_temp_fallback(tmp_path, monkeypatch):
    adapter = HttpAgentAdapter(endpoint_url="https://mp-staging.kaggle.net/models", model="anthropic/claude-sonnet-5@default", api_key="k")
    adapter.initialize(scenario_id="http-err", workspace_path=tmp_path, prompt="Fix")

    err_resp = MagicMock(status_code=500, text="Internal proxy error")
    with patch("requests.post", return_value=err_resp):
        res = adapter.run_trajectory(problem_statement="Fix", max_turns=2)
        assert res.failure_category == "FM-API"
        assert "HTTP 500" in (res.error_message or "")

    # Temperature unsupported 400 retries cleanly without temperature
    bad_temp = MagicMock(status_code=400, text="`temperature` is deprecated for this model.")
    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {
        "choices": [{"message": {"role": "assistant", "content": "```json\n{\"tool\": \"finish_task\", \"args\": {\"summary\": \"done\"}}\n```"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": {"input_tokens_cost_nanodollars": 1000, "output_tokens_cost_nanodollars": 2000}},
    }
    with patch("requests.post", side_effect=[bad_temp, ok_resp]) as mock_post, \
         patch.object(HttpAgentAdapter, "extract_patch", return_value="diff"):
        res_ok = adapter.run_trajectory(problem_statement="Fix", max_turns=2)
        assert res_ok.failure_category is None
        assert res_ok.exit_code == 0
        assert res_ok.total_cost_usd == pytest.approx(3e-6)
        assert "temperature" not in mock_post.call_args_list[1].kwargs["json"]


def test_http_adapter_path_traversal_blocked(tmp_path):
    adapter = HttpAgentAdapter(endpoint_url="http://fake-llm/v1")
    adapter.initialize(scenario_id="http-jail", workspace_path=tmp_path, prompt="Fix")
    assert "Access denied" in adapter.dispatch_tool("read_file", {"path": "../../etc/passwd"})
    assert "Access denied" in adapter.dispatch_tool("write_file", {"path": "../escape.txt", "content": "x"})
