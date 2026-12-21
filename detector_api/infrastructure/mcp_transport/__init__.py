"""Transport MCP générique, sans connaissance des outils propres à chaque serveur."""
from detector_api.infrastructure.mcp_transport.connection import (
    HttpMCPConnection,
    ManagedConnection,
    SessionMCPConnection,
    StdioMCPConnection,
    ToolCaller,
)

__all__ = [
    "HttpMCPConnection",
    "ManagedConnection",
    "SessionMCPConnection",
    "StdioMCPConnection",
    "ToolCaller",
]
