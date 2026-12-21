"""Doublures de test : remplacent un serveur MCP sans lancer de processus."""
from __future__ import annotations

from typing import Any, Callable, Mapping

from detector_api.domain.errors import ServiceUnavailableError

Handler = Callable[[Mapping[str, Any]], Any] | Any


class FakeConnection:
    """Implémente ``ManagedConnection`` ; chaque outil renvoie une valeur ou lève une erreur."""

    def __init__(
        self,
        name: str,
        handlers: Mapping[str, Handler] | None = None,
        *,
        start_error: str | None = None,
    ) -> None:
        self._name = name
        self._handlers = dict(handlers or {})
        self._start_error = start_error
        self._started = False
        self._last_error: str | None = None
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.stopped = False

    @property
    def name(self) -> str:
        return self._name

    @property
    def last_error(self) -> str | None:
        return self._last_error

    async def start(self) -> None:
        if self._start_error:
            self._last_error = self._start_error
            raise ServiceUnavailableError(self._start_error, service=self._name)
        self._started = True

    async def stop(self) -> None:
        self._started = False
        self.stopped = True

    async def ping(self) -> bool:
        return self._started

    async def call_tool(self, tool: str, arguments: Mapping[str, Any]) -> Any:
        if not self._started:
            raise ServiceUnavailableError(self._last_error or "non connecté", service=self._name)
        self.calls.append((tool, dict(arguments)))
        handler = self._handlers[tool]
        value = handler(arguments) if callable(handler) else handler
        if isinstance(value, BaseException):
            raise value
        return value
