"""Unit tests for DockerSandbox and Sandbox Factory."""

from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from acrb.sandbox.base import BaseSandbox, CommandResult, PatchResult
from acrb.sandbox.docker_sandbox import DockerSandbox
from acrb.sandbox.factory import create_sandbox
from acrb.sandbox.local_sandbox import LocalProcessSandbox


def test_sandbox_factory_creation():
    # Process sandbox
    sb_proc = create_sandbox(sandbox_type="process", sandbox_id="proc_1")
    assert isinstance(sb_proc, LocalProcessSandbox)

    sb_local = create_sandbox(sandbox_type="local", sandbox_id="proc_2")
    assert isinstance(sb_local, LocalProcessSandbox)

    # Auto sandbox creates LocalProcessSandbox if docker is unavailable or DockerSandbox if available
    sb_auto = create_sandbox(sandbox_type="auto", sandbox_id="auto_1")
    assert isinstance(sb_auto, BaseSandbox)

    # Invalid backend
    with pytest.raises(ValueError, match="Unknown sandbox_type"):
        create_sandbox(sandbox_type="invalid_backend", sandbox_id="err_1")


def test_docker_sandbox_availability_check():
    # Check is_docker_available runs cleanly
    avail = DockerSandbox.is_docker_available()
    assert isinstance(avail, bool)


def test_docker_sandbox_setup_and_execution_mocked(tmp_path):
    sandbox = DockerSandbox(sandbox_id="mock_docker_01")

    with patch.object(DockerSandbox, "is_docker_available", return_value=True), \
         patch("subprocess.run") as mock_subproc:

        # Mock start container
        mock_subproc.return_value = MagicMock(returncode=0, stdout="mock_container_id", stderr="")

        ws = sandbox.setup(
            scenario_id="py-mock",
            files={"main.py": "print('docker')\n"},
            setup_commands=["echo setup"]
        )

        assert sandbox.is_active
        assert ws.exists()
        assert (ws / "main.py").exists()

        # Verify docker run was called with security containment flags
        call_args_list = mock_subproc.call_args_list
        start_call = call_args_list[0][0][0]
        assert "docker" in start_call
        assert "run" in start_call
        assert "--network" in start_call
        assert "none" in start_call
        assert "--memory" in start_call
        assert "4g" in start_call
        assert "--cpus" in start_call
        assert "2.0" in start_call

        # Mock run command inside docker
        mock_subproc.return_value = MagicMock(returncode=0, stdout="output from container", stderr="")
        cmd_res = sandbox.run_command("python main.py")
        assert cmd_res.exit_code == 0
        assert cmd_res.stdout == "output from container"

        # Mock read_file and write_file
        sandbox.write_file("output.txt", "hello container")
        assert sandbox.read_file("output.txt") == "hello container"

        # Mock apply patch
        patch_text = "--- a/main.py\n+++ b/main.py\n@@ -1 +1 @@\n-print('docker')\n+print('fixed')\n"
        patch_res = sandbox.apply_patch(patch_text)
        assert patch_res.success

        # Teardown
        sandbox.teardown()
        assert not sandbox.is_active


def test_docker_sandbox_not_available_raises():
    sandbox = DockerSandbox(sandbox_id="no_docker")
    with patch.object(DockerSandbox, "is_docker_available", return_value=False):
        with pytest.raises(RuntimeError, match="Docker daemon is not reachable"):
            sandbox.setup("s1", {})
