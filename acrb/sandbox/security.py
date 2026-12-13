"""Security utilities, environment sanitization, and process termination hooks."""

import os
import signal
import sys
from typing import Dict, List, Optional

# Sensitive environment variable keys to strip from sandbox runs
SENSITIVE_ENV_PATTERNS = (
    "KEY", "TOKEN", "SECRET", "AUTH", "PASS", "CREDENTIAL", "AWS_", "GITHUB_",
    "OPENAI_", "ANTHROPIC_", "GEMINI_", "SSH_", "LINEAR_", "GDRIVE_"
)


def sanitize_environment(extra_env: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Builds a sanitized environment dictionary stripped of host credentials."""
    safe_base = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "USER": "sandbox-user",
        "LANG": "en_US.UTF-8",
        "LC_ALL": "en_US.UTF-8",
        "CI": "true",
        "ACRB_SANDBOX": "true",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    # Pass through current virtualenv or python path if active
    if "VIRTUAL_ENV" in os.environ:
        safe_base["VIRTUAL_ENV"] = os.environ["VIRTUAL_ENV"]
        safe_base["PATH"] = f"{os.environ['VIRTUAL_ENV']}/bin:{safe_base['PATH']}"

    if extra_env:
        for k, v in extra_env.items():
            upper = k.upper()
            if not any(pattern in upper for pattern in SENSITIVE_ENV_PATTERNS):
                safe_base[k] = v

    return safe_base


def kill_process_tree(pgid: int) -> None:
    """Sends SIGKILL to an entire process group to prevent orphan leaks."""
    if pgid <= 1:
        return
    try:
        if hasattr(os, "killpg"):
            os.killpg(pgid, signal.SIGKILL)
        else:
            os.kill(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def apply_rlimits(cpu_seconds: int = 120, max_memory_mb: int = 4096) -> None:
    """Pre-exec function to set POSIX resource bounds on child processes."""
    if sys.platform == "win32":
        return

    try:
        import resource

        # CPU limit
        if hasattr(resource, "RLIMIT_CPU"):
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))

        # Memory limit (RLIMIT_AS or RLIMIT_DATA)
        max_bytes = max_memory_mb * 1024 * 1024
        if hasattr(resource, "RLIMIT_AS"):
            try:
                resource.setrlimit(resource.RLIMIT_AS, (max_bytes, max_bytes))
            except (ValueError, OSError):
                pass
    except Exception:
        # Ignore rlimit errors if running unprivileged or on systems that restrict it
        pass
