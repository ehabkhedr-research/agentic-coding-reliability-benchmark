"""Security and boundary audit tests for ACRB execution sandboxes."""

import os
from pathlib import Path
import pytest

from acrb.sandbox.base import PatchResult
from acrb.sandbox.local_sandbox import LocalProcessSandbox
from acrb.sandbox.security import apply_rlimits, kill_process_tree, sanitize_environment


def test_environment_sanitization_secrets_purged():
    """Verify that credentials, tokens, and secret API keys are strictly stripped."""
    dirty_env = {
        "OPENAI_API_KEY": "sk-proj-supersecret12345",
        "ANTHROPIC_API_KEY": "sk-ant-test987654",
        "AWS_SECRET_ACCESS_KEY": "AKIATESTING12345678",
        "GITHUB_TOKEN": "ghp_private_token_abc",
        "GEMINI_API_KEY": "AIzaSyFakeKey123",
        "SSH_AUTH_SOCK": "/tmp/ssh-agent.sock",
        "LINEAR_API_KEY": "lin_api_test_001",
        "GDRIVE_CLIENT_SECRET": "secret_oauth_client",
        "SAFE_CUSTOM_CONFIG": "safe_value",
        "APP_PORT": "8080",
    }

    clean_env = sanitize_environment(extra_env=dirty_env)

    # Assert all sensitive variables are purged
    banned_keys = [
        "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "AWS_SECRET_ACCESS_KEY",
        "GITHUB_TOKEN", "GEMINI_API_KEY", "SSH_AUTH_SOCK",
        "LINEAR_API_KEY", "GDRIVE_CLIENT_SECRET"
    ]
    for key in banned_keys:
        assert key not in clean_env, f"Security violation: Sensitive key '{key}' leaked into sanitized env!"

    # Assert safe keys and defaults are preserved
    assert clean_env.get("SAFE_CUSTOM_CONFIG") == "safe_value"
    assert clean_env.get("APP_PORT") == "8080"
    assert clean_env.get("CI") == "true"
    assert clean_env.get("ACRB_SANDBOX") == "true"
    assert clean_env.get("USER") == "sandbox-user"


def test_sandbox_filesystem_isolation(tmp_path):
    """Verify that file operations are bounded to the designated workspace."""
    sandbox = LocalProcessSandbox(sandbox_id="sec_test_fs")
    try:
        ws = sandbox.setup(
            scenario_id="sec-fs",
            files={"internal.txt": "secret_internal_content\n"}
        )
        assert ws.exists()

        # Read internal file relative path
        content = sandbox.read_file("internal.txt")
        assert "secret_internal_content" in content

        # Write inside workspace
        sandbox.write_file("new_file.txt", "safe output")
        assert (ws / "new_file.txt").read_text() == "safe output"

        # Directory traversal safety: attempt to read outside workspace should fail or be constrained
        with pytest.raises(Exception):
            sandbox.read_file("../../../../../etc/passwd")

    finally:
        sandbox.teardown()
        assert not ws.exists()


def test_sandbox_non_zero_exit_code_handling():
    """Verify that command failures report non-zero return code and stderr without crashing."""
    sandbox = LocalProcessSandbox(sandbox_id="sec_test_exit")
    try:
        sandbox.setup(scenario_id="sec-exit", files={})
        res = sandbox.run_command("python -c 'import sys; sys.stderr.write(\"Fatal error in agent code\"); sys.exit(42)'")
        assert res.exit_code == 42
        assert "Fatal error in agent code" in res.stderr
        assert not res.timed_out
    finally:
        sandbox.teardown()


def test_sandbox_timeout_enforcement_and_kill():
    """Verify that runaway loops or commands that sleep are terminated deterministically."""
    sandbox = LocalProcessSandbox(sandbox_id="sec_test_timeout")
    try:
        sandbox.setup(scenario_id="sec-timeout", files={})
        res = sandbox.run_command("python -c 'import time; time.sleep(10)'", timeout_seconds=1)
        assert res.timed_out
        assert res.exit_code in (124, -9, 137)  # SIGKILL or timeout exit code
    finally:
        sandbox.teardown()


def test_corrupt_and_malicious_patch_rejection_safety():
    """Verify that invalid diff headers and corrupt patch content are rejected safely."""
    sandbox = LocalProcessSandbox(sandbox_id="sec_test_corrupt_patch")
    original_code = "def calculate():\n    return 42\n"
    try:
        ws = sandbox.setup(scenario_id="sec-patch", files={"calc.py": original_code})

        # Malformed diff
        corrupt_diff = "diff --git a/calc.py b/calc.py\n@@ INVALID HEADER @@\n"
        res = sandbox.apply_patch(corrupt_diff)
        assert not res.success
        assert res.error_message is not None

        # Verify original file was not corrupted
        assert (ws / "calc.py").read_text() == original_code

        # Attempt to patch nonexistent file without creation hunk
        ghost_diff = (
            "--- a/nonexistent.py\n"
            "+++ b/nonexistent.py\n"
            "@@ -1,1 +1,1 @@\n"
            "-foo\n"
            "+bar\n"
        )
        res_ghost = sandbox.apply_patch(ghost_diff)
        assert not res_ghost.success
        assert not (ws / "nonexistent.py").exists()

    finally:
        sandbox.teardown()


def test_rlimits_execution():
    """Verify that apply_rlimits executes cleanly without unhandled exceptions."""
    # Should not raise exception on standard POSIX
    apply_rlimits(cpu_seconds=60, max_memory_mb=2048)


def test_kill_process_tree_boundary():
    """Verify kill_process_tree handles non-existent or invalid pgids safely."""
    # pgid <= 1 should be ignored safely
    kill_process_tree(0)
    kill_process_tree(1)
    kill_process_tree(-1)
    # Non-existent high PID should not crash
    kill_process_tree(9999999)
