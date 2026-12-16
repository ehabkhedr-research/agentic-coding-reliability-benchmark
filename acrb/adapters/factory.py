"""Agent Adapter creation factory."""

from typing import Any, Dict, Optional
from acrb.adapters.base import BaseAgentAdapter
from acrb.adapters.cli_adapter import CliAgentAdapter
from acrb.adapters.http_adapter import HttpAgentAdapter
from acrb.adapters.mcp_adapter import McpAgentAdapter
from acrb.adapters.mock_adapter import MockAgentAdapter


def create_adapter(
    agent_id: str = "mock:perfect",
    config: Optional[Dict[str, Any]] = None
) -> BaseAgentAdapter:
    """Instantiates an agent adapter based on prefix identifier."""
    cfg = config or {}
    parts = agent_id.split(":", 1)
    prefix = parts[0].lower()
    suffix = parts[1] if len(parts) > 1 else ""

    if prefix == "mock":
        mode = suffix or "perfect"
        return MockAgentAdapter(mode=mode, config=cfg)
    elif prefix == "cli":
        binary = suffix or "aider"
        return CliAgentAdapter(binary=binary, config=cfg)
    elif prefix in ("http", "react", "openai"):
        if suffix.startswith(("http://", "https://")):
            return HttpAgentAdapter(endpoint_url=suffix, config=cfg)
        model = suffix or "gpt-4o"
        return HttpAgentAdapter(model=model, config=cfg)
    elif prefix == "mcp":
        return McpAgentAdapter(server_command=suffix or "npx -y @modelcontextprotocol/server-filesystem", config=cfg)
    else:
        raise ValueError(f"Unknown agent specification format: '{agent_id}'")
