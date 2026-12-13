"""Agent adapter subsystem."""

from acrb.adapters.base import BaseAgentAdapter
from acrb.adapters.cli_adapter import CliAgentAdapter
from acrb.adapters.factory import create_adapter
from acrb.adapters.http_adapter import HttpAgentAdapter
from acrb.adapters.mcp_adapter import McpAgentAdapter
from acrb.adapters.mock_adapter import MockAgentAdapter

__all__ = [
    "BaseAgentAdapter",
    "CliAgentAdapter",
    "HttpAgentAdapter",
    "McpAgentAdapter",
    "MockAgentAdapter",
    "create_adapter",
]
