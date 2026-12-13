"""Sandbox instantiation factory."""

from typing import Optional
from acrb.sandbox.base import BaseSandbox
from acrb.sandbox.docker_sandbox import DockerSandbox
from acrb.sandbox.local_sandbox import LocalProcessSandbox


def create_sandbox(
    sandbox_type: str = "auto",
    sandbox_id: str = "run",
    image_name: Optional[str] = None
) -> BaseSandbox:
    """Creates a sandbox instance based on requested type and system capability."""
    sb_type = sandbox_type.lower()

    if sb_type == "docker":
        return DockerSandbox(sandbox_id=sandbox_id, image_name=image_name)
    elif sb_type in ("process", "local"):
        return LocalProcessSandbox(sandbox_id=sandbox_id)
    elif sb_type == "auto":
        if DockerSandbox.is_docker_available():
            return DockerSandbox(sandbox_id=sandbox_id, image_name=image_name)
        return LocalProcessSandbox(sandbox_id=sandbox_id)
    else:
        raise ValueError(f"Unknown sandbox_type '{sandbox_type}'. Choose 'auto', 'docker', or 'process'.")
