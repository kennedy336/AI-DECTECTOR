"""Contrats (ports) dont dépendent les services et les routes.

Chaque contrat est petit et ciblé (principe de ségrégation des interfaces) :
une route de plagiat ne dépend que de ``PlagiarismChecker``, jamais du
détecteur d'IA ni du transport MCP.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from detector_api.domain.models import AIDetectionOptions


@runtime_checkable
class AIDetector(Protocol):
    """Détecte si un texte a été généré par une IA."""

    async def detect_text(self, text: str, options: AIDetectionOptions) -> dict[str, Any]: ...


@runtime_checkable
class AIModelCatalog(Protocol):
    """Liste les modèles de détection d'IA disponibles."""

    async def list_models(self) -> dict[str, Any]: ...


@runtime_checkable
class PlagiarismChecker(Protocol):
    """Cherche sur le Web les passages d'un texte qui existent déjà ailleurs."""

    async def check(self, text: str) -> dict[str, Any]: ...


@runtime_checkable
class PlagiarismQuote(Protocol):
    """Indique ce que coûterait une vérification (nombre de mots, gratuite ou non), sans la lancer."""

    async def preview(self, text: str) -> dict[str, Any]: ...


@runtime_checkable
class PlagiarismReports(Protocol):
    """Relit le rapport d'une vérification déjà lancée (utile si elle a pris du temps)."""

    async def get_report(self, check_id: str) -> dict[str, Any]: ...


@runtime_checkable
class PlagiarismAccount(Protocol):
    """Informations du compte du service de plagiat (vérifications gratuites restantes...)."""

    async def get_account(self) -> dict[str, Any]: ...


@runtime_checkable
class TextExtractor(Protocol):
    """Extrait le texte brut d'un fichier envoyé (txt, md, html, docx, pdf...)."""

    @property
    def supported_extensions(self) -> tuple[str, ...]: ...

    def extract(self, filename: str, content: bytes) -> str: ...


@runtime_checkable
class ServiceHealth(Protocol):
    """État d'un service externe, utilisé par la route de santé."""

    @property
    def name(self) -> str: ...

    @property
    def last_error(self) -> str | None: ...

    async def ping(self) -> bool: ...
