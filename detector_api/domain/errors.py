"""Erreurs métier.

Elles ne connaissent pas HTTP : la couche API les traduit en statuts
(voir ``detector_api/api/error_handlers.py``).
"""
from __future__ import annotations

from typing import Any, Mapping


class DetectorAPIError(Exception):
    """Base de toutes les erreurs prévues de l'application."""

    code = "internal_error"

    def __init__(self, detail: str, *, service: str | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.service = service

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.detail, "service": self.service}


class ServiceUnavailableError(DetectorAPIError):
    """Le serveur MCP n'est pas démarré ou la connexion est perdue."""

    code = "service_unavailable"


class UpstreamToolError(DetectorAPIError):
    """L'outil MCP a refusé la demande (paramètre invalide, modèle inconnu...)."""

    code = "tool_error"


class UpstreamCallError(DetectorAPIError):
    """L'appel MCP a échoué pendant le transport ou côté serveur."""

    code = "upstream_error"


class UpstreamTimeoutError(UpstreamCallError):
    """Le serveur MCP n'a pas répondu dans le délai configuré."""

    code = "upstream_timeout"


class UnsupportedFileTypeError(DetectorAPIError):
    """Le format du fichier envoyé n'est pas pris en charge."""

    code = "unsupported_file_type"


class InvalidFileError(DetectorAPIError):
    """Le fichier est illisible, vide, ou ne contient pas de texte exploitable."""

    code = "invalid_file"


class FileTooLargeError(DetectorAPIError):
    """Le fichier dépasse la taille autorisée."""

    code = "file_too_large"


class CheckPendingError(DetectorAPIError):
    """La vérification n'est pas terminée dans le délai d'attente ; elle continue côté serveur."""

    code = "check_pending"

    def __init__(self, detail: str, *, service: str | None = None, check_id: str | None = None) -> None:
        super().__init__(detail, service=service)
        self.check_id = check_id

    def to_dict(self) -> dict[str, Any]:
        return {**super().to_dict(), "check_id": self.check_id}


class PaidCheckRefusedError(DetectorAPIError):
    """La vérification coûterait des crédits payants alors que seules les vérifications gratuites sont permises."""

    code = "paid_check_refused"

    def __init__(self, detail: str, *, service: str | None = None, payload: Mapping[str, Any] | None = None) -> None:
        super().__init__(detail, service=service)
        self.payload = dict(payload or {})

    def to_dict(self) -> dict[str, Any]:
        return {**super().to_dict(), "upstream": self.payload}


class ModelNotReadyError(DetectorAPIError):
    """Le modèle de détection est en cours de téléchargement ou son téléchargement a échoué."""

    def __init__(
        self,
        detail: str,
        *,
        service: str | None = None,
        failed: bool = False,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(detail, service=service)
        self.failed = failed
        self.code = "model_download_failed" if failed else "model_downloading"
        self.payload = dict(payload or {})

    def to_dict(self) -> dict[str, Any]:
        return {**super().to_dict(), "upstream": self.payload}
