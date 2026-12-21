"""Racine de composition : le seul endroit qui assemble les classes concrètes.

Pour changer de service (comme le passage de Byakugan à Plagiarism.Free), on écrit
un adaptateur et on le branche ici ; les routes et le service d'analyse ne changent pas.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Sequence

from detector_api.application.analysis import AnalysisService
from detector_api.application.documents import DocumentReader
from detector_api.config import Settings
from detector_api.domain.errors import ServiceUnavailableError
from detector_api.domain.ports import (
    AIDetector,
    AIModelCatalog,
    PlagiarismAccount,
    PlagiarismChecker,
    PlagiarismQuote,
    PlagiarismReports,
)
from detector_api.infrastructure.adapters import AIDetectAdapter, PlagiarismFreeAdapter
from detector_api.infrastructure.file_extraction import default_text_extractor
from detector_api.infrastructure.mcp_transport import (
    HttpMCPConnection,
    ManagedConnection,
    StdioMCPConnection,
)
from detector_api.infrastructure.mcp_transport.http_auth import build_http_auth

logger = logging.getLogger(__name__)

PLAGIARISM_FREE_LOGIN_HINT = (
    "Connectez-vous une fois avec : python -m detector_api.cli.plagiarism_free_login, "
    "puis redémarrez l'API (ou définissez PLAGIARISM_FREE_API_KEY)."
)


@dataclass(frozen=True)
class ServiceHealthReport:
    name: str
    connected: bool
    error: str | None


class ServiceContainer:
    """Contient les services prêts à l'emploi et gère le cycle de vie des connexions."""

    def __init__(
        self,
        *,
        connections: Sequence[ManagedConnection],
        ai_detector: AIDetector,
        ai_model_catalog: AIModelCatalog,
        plagiarism_checker: PlagiarismChecker,
        plagiarism_quote: PlagiarismQuote,
        plagiarism_reports: PlagiarismReports,
        plagiarism_account: PlagiarismAccount,
        analysis_service: AnalysisService,
        document_reader: DocumentReader,
    ) -> None:
        self._connections = tuple(connections)
        self.ai_detector = ai_detector
        self.ai_model_catalog = ai_model_catalog
        self.plagiarism_checker = plagiarism_checker
        self.plagiarism_quote = plagiarism_quote
        self.plagiarism_reports = plagiarism_reports
        self.plagiarism_account = plagiarism_account
        self.analysis_service = analysis_service
        self.document_reader = document_reader

    async def start(self) -> None:
        """Connecte chaque serveur ; un échec n'empêche pas l'autre de fonctionner.

        Les connexions sont ouvertes l'une après l'autre, dans la tâche du cycle de vie,
        car le SDK MCP exige que la fermeture se fasse dans la tâche qui a ouvert.
        """
        for connection in self._connections:
            try:
                await connection.start()
            except ServiceUnavailableError as exc:
                logger.error("%s", exc.detail)

    async def stop(self) -> None:
        for connection in reversed(self._connections):
            await connection.stop()

    async def health(self) -> list[ServiceHealthReport]:
        alive = await asyncio.gather(*(connection.ping() for connection in self._connections))
        return [
            ServiceHealthReport(
                name=connection.name,
                connected=is_alive,
                error=None if is_alive else connection.last_error,
            )
            for connection, is_alive in zip(self._connections, alive)
        ]


def build_container(settings: Settings) -> ServiceContainer:
    """Assemble les connexions MCP, les adaptateurs et les services."""
    ai_detect_connection = StdioMCPConnection(settings.ai_detect)
    plagiarism_connection = HttpMCPConnection(
        settings.plagiarism_free, build_http_auth, PLAGIARISM_FREE_LOGIN_HINT
    )

    ai_detect = AIDetectAdapter(ai_detect_connection)
    plagiarism = PlagiarismFreeAdapter(
        plagiarism_connection,
        poll_interval=settings.plagiarism_check.poll_interval,
        max_wait=settings.plagiarism_check.max_wait,
        allow_credits=settings.plagiarism_check.allow_credits,
    )

    return ServiceContainer(
        connections=[ai_detect_connection, plagiarism_connection],
        ai_detector=ai_detect,
        ai_model_catalog=ai_detect,
        plagiarism_checker=plagiarism,
        plagiarism_quote=plagiarism,
        plagiarism_reports=plagiarism,
        plagiarism_account=plagiarism,
        analysis_service=AnalysisService(ai_detect, plagiarism),
        document_reader=DocumentReader(default_text_extractor(), settings.uploads.max_bytes),
    )
