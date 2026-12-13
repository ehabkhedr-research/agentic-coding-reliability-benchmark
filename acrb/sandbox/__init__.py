"""Hermetic execution sandboxes."""

from acrb.sandbox.base import BaseSandbox, CommandResult, PatchResult
from acrb.sandbox.docker_sandbox import DockerSandbox
from acrb.sandbox.factory import create_sandbox
from acrb.sandbox.local_sandbox import LocalProcessSandbox
from acrb.sandbox.security import apply_rlimits, kill_process_tree, sanitize_environment

__all__ = [
    "BaseSandbox",
    "CommandResult",
    "DockerSandbox",
    "LocalProcessSandbox",
    "PatchResult",
    "apply_rlimits",
    "create_sandbox",
    "kill_process_tree",
    "sanitize_environment",
]
