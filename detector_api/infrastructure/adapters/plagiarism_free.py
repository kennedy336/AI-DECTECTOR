"""Adaptateur vers le serveur MCP de Plagiarism.Free (recherche sur le Web public).

Déroulement d'une vérification :

1. ``check_plagiarism`` sans ``confirm`` : aperçu du coût, rien n'est lancé.
2. Si la vérification est gratuite (une des vérifications gratuites du jour), ou si les
   crédits payants sont autorisés, ``check_plagiarism`` avec ``confirm=true`` la lance.
   Sinon ``PaidCheckRefusedError`` : l'API ne dépense jamais de crédits sans autorisation.
3. ``get_check`` est relu jusqu'au statut ``done``. Si l'attente dépasse ``max_wait``,
   ``CheckPendingError`` rend le ``check_id`` pour relire le rapport plus tard.

L'outil ``check_ai_writing`` de Plagiarism.Free n'est volontairement pas utilisé :
la détection d'IA est confiée à ai-detect.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable

from detector_api.domain.errors import CheckPendingError, PaidCheckRefusedError, UpstreamToolError
from detector_api.infrastructure.adapters._payload import as_object
from detector_api.infrastructure.mcp_transport import ToolCaller

CHECK_TOOL = "check_plagiarism"
GET_CHECK_TOOL = "get_check"
ACCOUNT_TOOL = "get_account"

TEXT_ARGUMENT = "text"
CONFIRM_ARGUMENT = "confirm"
CHECK_ID_ARGUMENT = "check_id"

_CHECK_ID_KEYS = ("check_id", "id", "checkId")
_DONE_STATUSES = {"done", "completed", "complete", "finished"}
_FAILED_STATUSES = {"failed", "error", "cancelled", "canceled"}


class PlagiarismFreeAdapter:
    """Implémente ``PlagiarismChecker``, ``PlagiarismQuote``, ``PlagiarismReports`` et ``PlagiarismAccount``."""

    def __init__(
        self,
        caller: ToolCaller,
        *,
        poll_interval: float,
        max_wait: float,
        allow_credits: bool = False,
        sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._caller = caller
        self._poll_interval = poll_interval
        self._max_wait = max_wait
        self._allow_credits = allow_credits
        self._sleep = sleep
        self._clock = clock

    async def preview(self, text: str) -> dict[str, Any]:
        return as_object(await self._caller.call_tool(CHECK_TOOL, {TEXT_ARGUMENT: text}))

    async def check(self, text: str) -> dict[str, Any]:
        started_at = self._clock()
        report = await self.preview(text)
        if report.get("confirmation_required"):
            self._ensure_affordable(report)
            report = as_object(
                await self._caller.call_tool(CHECK_TOOL, {TEXT_ARGUMENT: text, CONFIRM_ARGUMENT: True})
            )
        check_id = find_check_id(report)
        while check_id is not None and not self._is_finished(report):
            if self._clock() - started_at >= self._max_wait:
                raise CheckPendingError(
                    f"La vérification {check_id} n'est pas terminée après {self._max_wait:g} s ; "
                    "elle continue chez Plagiarism.Free. Relisez-la plus tard avec son check_id.",
                    service=self._caller.name,
                    check_id=check_id,
                )
            await self._sleep(self._poll_interval)
            report = await self.get_report(check_id)
        return report

    async def get_report(self, check_id: str) -> dict[str, Any]:
        report = as_object(await self._caller.call_tool(GET_CHECK_TOOL, {CHECK_ID_ARGUMENT: check_id}))
        self._is_finished(report)  # lève une erreur si la vérification a échoué
        return report

    async def get_account(self) -> dict[str, Any]:
        return as_object(await self._caller.call_tool(ACCOUNT_TOOL, {}))

    def _ensure_affordable(self, preview: dict[str, Any]) -> None:
        """Refuse de confirmer une vérification qui dépenserait des crédits payants."""
        if self._allow_credits or not _costs_credits(preview):
            return
        left = preview.get("free_checks_left_today")
        reason = (
            "plus aucune vérification gratuite aujourd'hui"
            if left == 0
            else "cette vérification consommerait des crédits payants"
        )
        raise PaidCheckRefusedError(
            f"Vérification non lancée : {reason} ({preview.get('cost') or 'coût inconnu'}). "
            "Réessayez demain, ou définissez PLAGIARISM_FREE_ALLOW_CREDITS=true pour autoriser les crédits.",
            service=self._caller.name,
            payload=preview,
        )

    def _is_finished(self, report: dict[str, Any]) -> bool:
        status = str(report.get("status") or "").lower()
        if status in _FAILED_STATUSES:
            raise UpstreamToolError(
                str(report.get("error") or report.get("message") or "La vérification de plagiat a échoué"),
                service=self._caller.name,
            )
        # Sans statut, la réponse est considérée comme un résultat final.
        return status in _DONE_STATUSES or not status


def _costs_credits(preview: dict[str, Any]) -> bool:
    cost = preview.get("cost_credits")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
        return cost > 0
    # Coût absent ou illisible : prudence, on ne confirme que s'il reste des vérifications gratuites.
    left = preview.get("free_checks_left_today")
    return not (isinstance(left, int) and left > 0)


def find_check_id(report: dict[str, Any]) -> str | None:
    for key in _CHECK_ID_KEYS:
        value = report.get(key)
        if value:
            return str(value)
    return None
