"""Tests du vrai transport stdio, contre un petit serveur MCP local."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

from detector_api.config import MCPServerConfig
from detector_api.domain.errors import (
    ServiceUnavailableError,
    UpstreamTimeoutError,
    UpstreamToolError,
)
from detector_api.infrastructure.mcp_transport import StdioMCPConnection

FAKE_SERVER = Path(__file__).parent / "fixtures" / "fake_mcp_server.py"


def fake_server_config(**overrides) -> MCPServerConfig:
    options = {
        "name": "fake",
        "command": sys.executable,
        "args": (str(FAKE_SERVER),),
        "inherit_env": True,
        "startup_timeout": 30.0,
        "call_timeout": 10.0,
    }
    options.update(overrides)
    return MCPServerConfig(**options)


def run(coro):
    return asyncio.run(coro)


def test_start_call_ping_and_stop():
    async def scenario():
        connection = StdioMCPConnection(fake_server_config())
        await connection.start()
        try:
            assert await connection.ping() is True
            assert await connection.call_tool("echo", {"text": "bonjour"}) == {"echo": "bonjour"}
        finally:
            await connection.stop()
        assert await connection.ping() is False

    run(scenario())


def test_tool_error_is_translated():
    async def scenario():
        connection = StdioMCPConnection(fake_server_config())
        await connection.start()
        try:
            with pytest.raises(UpstreamToolError) as error:
                await connection.call_tool("fail", {})
            assert error.value.service == "fake"
        finally:
            await connection.stop()

    run(scenario())


def test_call_timeout_is_translated():
    async def scenario():
        connection = StdioMCPConnection(fake_server_config(call_timeout=0.5))
        await connection.start()
        try:
            with pytest.raises(UpstreamTimeoutError):
                await connection.call_tool("slow", {"seconds": 5})
            # La connexion reste utilisable après un délai dépassé.
            assert await connection.call_tool("echo", {"text": "encore"}) == {"echo": "encore"}
        finally:
            await connection.stop()

    run(scenario())


def test_call_before_start_reports_unavailable():
    async def scenario():
        with pytest.raises(ServiceUnavailableError):
            await StdioMCPConnection(fake_server_config()).call_tool("echo", {"text": "x"})

    run(scenario())


def test_missing_command_reports_unavailable_with_its_reason():
    async def scenario():
        connection = StdioMCPConnection(
            fake_server_config(command="commande-mcp-inexistante-123", args=(), startup_timeout=10.0)
        )
        with pytest.raises(ServiceUnavailableError) as error:
            await connection.start()
        assert "commande-mcp-inexistante-123" in error.value.detail
        assert connection.last_error == error.value.detail
        assert await connection.ping() is False

    run(scenario())
