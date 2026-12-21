"""Petit serveur MCP réel, lancé en stdio par les tests du transport."""
from __future__ import annotations

import asyncio

try:  # SDK MCP 2.x
    from mcp.server.mcpserver import MCPServer as Server
except ImportError:  # SDK MCP 1.x
    from mcp.server.fastmcp import FastMCP as Server

server = Server("fake")


@server.tool()
def echo(text: str) -> dict:
    """Renvoie le texte reçu."""
    return {"echo": text}


@server.tool()
def fail() -> dict:
    """Échoue toujours."""
    raise ValueError("échec volontaire")


@server.tool()
async def slow(seconds: float) -> dict:
    """Attend avant de répondre."""
    await asyncio.sleep(seconds)
    return {"slept": seconds}


if __name__ == "__main__":
    server.run()
