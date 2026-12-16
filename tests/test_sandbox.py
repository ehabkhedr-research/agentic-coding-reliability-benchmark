"""Unit tests for the LocalProcessSandbox hermetic execution environment."""

from pathlib import Path
from acrb.sandbox.local_sandbox import LocalProcessSandbox


def test_sandbox_lifecycle():
    sandbox = LocalProcessSandbox(sandbox_id="test_box")
    assert not sandbox.is_active

    files = {
        "hello.py": "print('hello world')\n",
        "nested/greet.txt": "welcome\n",
    }

    try:
        ws = sandbox.setup(scenario_id="py-test", files=files)
        assert sandbox.is_active
        assert ws.exists()
        assert (ws / "hello.py").exists()
        assert (ws / "nested/greet.txt").exists()

        # Run python script
        res = sandbox.run_command("python hello.py")
        assert res.exit_code == 0
        assert "hello world" in res.stdout
    finally:
        sandbox.teardown()
        assert not sandbox.is_active


def test_sandbox_apply_valid_patch():
    sandbox = LocalProcessSandbox(sandbox_id="test_patch_box")
    files = {
        "math_utils.py": "def add(a, b):\n    return a - b  # Bug\n",
    }

    patch = (
        "--- a/math_utils.py\n"
        "+++ b/math_utils.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b  # Bug\n"
        "+    return a + b\n"
    )

    try:
        ws = sandbox.setup(scenario_id="patch-test", files=files)
        patch_res = sandbox.apply_patch(patch)
        assert patch_res.success
        assert "return a + b" in (ws / "math_utils.py").read_text()

        # Re-applying an already-applied patch (HttpAgentAdapter / CliAgentAdapter flow) succeeds via --reverse --check
        reapply_res = sandbox.apply_patch(patch)
        assert reapply_res.success
    finally:
        sandbox.teardown()


def test_sandbox_apply_corrupt_patch():
    sandbox = LocalProcessSandbox(sandbox_id="test_corrupt_box")
    files = {"calc.py": "x = 1\n"}

    try:
        sandbox.setup(scenario_id="corrupt-test", files=files)
        patch_res = sandbox.apply_patch("MALFORMED DIFF NOT A PATCH")
        assert not patch_res.success
        assert patch_res.error_message is not None
    finally:
        sandbox.teardown()


def test_sandbox_command_timeout():
    sandbox = LocalProcessSandbox(sandbox_id="test_timeout_box")
    try:
        sandbox.setup(scenario_id="timeout-test", files={})
        res = sandbox.run_command("python -c 'import time; time.sleep(5)'", timeout_seconds=1)
        assert res.timed_out
        assert res.exit_code != 0
    finally:
        sandbox.teardown()
