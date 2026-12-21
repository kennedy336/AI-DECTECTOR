"""Connexions persistantes à des serveurs MCP.

``SessionMCPConnection`` porte tout ce qui est commun (démarrage, ping, appel
d'outil, traduction des erreurs). Chaque sous-classe ne fournit que l'ouverture
de son transport :

* ``StdioMCPConnection`` lance le serveur comme processus enfant (ai-detect) ;
* ``HttpMCPConnection`` joint un serveur distant en Streamable HTTP (Plagiarism.Free).

Les adaptateurs ne voient que le contrat ``ToolCaller``.
"""
from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from contextlib import AsyncExitStack
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

import httpx2
from mcp import ClientSession, StdioServerParameters
from mcp.client.oauth import OAuthError
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from detector_api.config import HttpMCPServerConfig, MCPServerConfig
from detector_api.domain.errors import (
    ServiceUnavailableError,
    UpstreamCallError,
    UpstreamTimeoutError,
    UpstreamToolError,
)
from detector_api.infrastructure.mcp_transport.result_parser import (
    error_text,
    is_error,
    parse_tool_result,
)

logger = logging.getLogger(__name__)

PING_TIMEOUT_SECONDS = 10.0


@runtime_checkable
class ToolCaller(Protocol):
    """Ce dont un adaptateur a besoin : appeler un outil MCP par son nom."""

    @property
    def name(self) -> str: ...

    async def call_tool(self, tool: str, arguments: Mapping[str, Any]) -> Any: ...


@runtime_checkable
class ManagedConnection(ToolCaller, Protocol):
    """Connexion dont l'application gère le cycle de vie et la santé."""

    @property
    def last_error(self) -> str | None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def ping(self) -> bool: ...


class SessionMCPConnection(ABC):
    """Base commune : une ``ClientSession`` MCP ouverte au démarrage et gardée ouverte.

    ``start`` et ``stop`` doivent être appelés depuis la même tâche asyncio
    (celle du cycle de vie FastAPI), car le SDK ouvre des groupes de tâches anyio.
    """

    def __init__(self, *, name: str, startup_timeout: float, call_timeout: float) -> None:
        self._name = name
        self._startup_timeout = startup_timeout
        self._call_timeout = call_timeout
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self._last_error: str | None = None

    @property
    def name(self) -> str:
        return self._name

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @abstractmethod
    async def _open_streams(self, stack: AsyncExitStack) -> tuple[Any, Any]:
        """Ouvre le transport et renvoie ses flux (lecture, écriture)."""

    @abstractmethod
    def _describe(self) -> str:
        """Description courte de la cible, pour les messages d'erreur."""

    def _explain_failure(self, exc: BaseException) -> str | None:
        """Message spécifique au transport pour une erreur donnée, ou None."""
        return None

    async def start(self) -> None:
        if self._session is not None:
            return
        stack = AsyncExitStack()
        try:
            read, write = await self._open_streams(stack)
            session = await stack.enter_async_context(ClientSession(read, write))
            await asyncio.wait_for(session.initialize(), timeout=self._startup_timeout)
        except Exception as exc:  # noqa: BLE001 - toute cause de démarrage est rapportée
            await _close_quietly(stack)
            self._last_error = self._start_failure_message(exc)
            raise ServiceUnavailableError(self._last_error, service=self.name) from exc

        self._stack = stack
        self._session = session
        self._last_error = None
        logger.info("Serveur MCP %s connecté (%s)", self.name, self._describe())

    async def stop(self) -> None:
        stack, self._stack, self._session = self._stack, None, None
        if stack is not None:
            await _close_quietly(stack)
            logger.info("Serveur MCP %s déconnecté", self.name)

    async def ping(self) -> bool:
        session = self._session
        if session is None:
            return False
        try:
            await asyncio.wait_for(session.send_ping(), timeout=PING_TIMEOUT_SECONDS)
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"Le serveur MCP {self.name} ne répond pas au ping : {self._reason(exc)}"
            return False
        return True

    async def call_tool(self, tool: str, arguments: Mapping[str, Any]) -> Any:
        session = self._session
        if session is None:
            raise ServiceUnavailableError(
                self._last_error or f"Le serveur MCP {self.name} n'est pas connecté",
                service=self.name,
            )
        try:
            result = await asyncio.wait_for(
                session.call_tool(tool, arguments=dict(arguments)), timeout=self._call_timeout
            )
        except asyncio.TimeoutError as exc:
            raise UpstreamTimeoutError(
                f"L'outil {tool} de {self.name} n'a pas répondu en {self._call_timeout:g} s",
                service=self.name,
            ) from exc
        except Exception as exc:  # noqa: BLE001
            self._last_error = f"Échec de l'appel {tool} : {self._reason(exc)}"
            error_type = ServiceUnavailableError if _find(exc, OAuthError) else UpstreamCallError
            raise error_type(self._last_error, service=self.name) from exc

        if is_error(result):
            raise UpstreamToolError(
                error_text(result) or f"L'outil {tool} de {self.name} a renvoyé une erreur",
                service=self.name,
            )
        return parse_tool_result(result)

    def _start_failure_message(self, exc: BaseException) -> str:
        if isinstance(exc, asyncio.TimeoutError):
            return (
                f"Le serveur MCP {self.name} ({self._describe()}) n'a pas répondu "
                f"en {self._startup_timeout:g} s au démarrage"
            )
        return f"Impossible de joindre le serveur MCP {self.name} ({self._describe()}) : {self._reason(exc)}"

    def _reason(self, exc: BaseException) -> str:
        return self._explain_failure(exc) or _reason(exc)


class StdioMCPConnection(SessionMCPConnection):
    """Serveur MCP lancé comme processus enfant, dialogue sur stdin/stdout."""

    def __init__(self, config: MCPServerConfig) -> None:
        super().__init__(
            name=config.name, startup_timeout=config.startup_timeout, call_timeout=config.call_timeout
        )
        self._config = config

    async def _open_streams(self, stack: AsyncExitStack) -> tuple[Any, Any]:
        params = StdioServerParameters(
            command=self._config.command,
            args=list(self._config.args),
            env=self._config.build_env(),
            cwd=self._config.cwd,
        )
        return await stack.enter_async_context(stdio_client(params))

    def _describe(self) -> str:
        return " ".join([self._config.command, *self._config.args])


class HttpMCPConnection(SessionMCPConnection):
    """Serveur MCP distant joint en Streamable HTTP, avec authentification."""

    def __init__(
        self,
        config: HttpMCPServerConfig,
        auth_factory: Callable[[HttpMCPServerConfig], httpx2.Auth],
        login_hint: str,
    ) -> None:
        super().__init__(
            name=config.name, startup_timeout=config.startup_timeout, call_timeout=config.call_timeout
        )
        self._config = config
        self._auth_factory = auth_factory
        self._login_hint = login_hint

    async def _open_streams(self, stack: AsyncExitStack) -> tuple[Any, Any]:
        client = await stack.enter_async_context(
            httpx2.AsyncClient(
                auth=self._auth_factory(self._config),
                timeout=httpx2.Timeout(30.0, read=max(300.0, self._config.call_timeout)),
            )
        )
        read, write, *_ = await stack.enter_async_context(
            streamable_http_client(self._config.url, http_client=client)
        )
        return read, write

    def _describe(self) -> str:
        return self._config.url

    def _explain_failure(self, exc: BaseException) -> str | None:
        oauth_error = _find(exc, OAuthError)
        if oauth_error is None:
            return None
        return f"authentification refusée ({oauth_error}). {self._login_hint}"


async def _close_quietly(stack: AsyncExitStack) -> None:
    try:
        await stack.aclose()
    except Exception:  # noqa: BLE001 - la fermeture ne doit pas masquer l'erreur d'origine
        logger.debug("Erreur ignorée pendant la fermeture d'une connexion MCP", exc_info=True)


def _find(exc: BaseException, error_type: type[BaseException]) -> BaseException | None:
    """Cherche une exception d'un type donné, y compris dans les groupes et les causes."""
    seen: set[int] = set()
    stack = [exc]
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, error_type):
            return current
        if isinstance(current, BaseExceptionGroup):
            stack.extend(current.exceptions)
        for linked in (current.__cause__, current.__context__):
            if linked is not None:
                stack.append(linked)
    return None


def _reason(exc: BaseException) -> str:
    """Message lisible, y compris pour les groupes d'exceptions d'anyio."""
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        return "; ".join(_reason(inner) for inner in exc.exceptions)
    return str(exc) or type(exc).__name__
