"""Réponses d'erreur documentées dans Swagger, partagées par les routes."""
from __future__ import annotations

from typing import Any

from detector_api.api.schemas import ErrorResponse

_DESCRIPTIONS = {
    202: "Vérification de plagiat encore en cours : relire GET /api/v1/plagiarism/checks/{check_id}.",
    402: "Vérification non lancée : elle coûterait des crédits payants (plus de vérification gratuite aujourd'hui).",
    413: "Fichier trop volumineux.",
    415: "Format de fichier non pris en charge.",
    422: "Requête ou fichier invalide, ou paramètre refusé par le service.",
    502: "Échec de l'appel au serveur MCP.",
    503: "Service indisponible (non connecté), ou modèle d'IA en téléchargement (en-tête Retry-After).",
    504: "Le service n'a pas répondu à temps.",
}

TEXT_ERRORS = (422, 502, 503, 504)
FILE_ERRORS = (413, 415, *TEXT_ERRORS)


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {status: {"model": ErrorResponse, "description": _DESCRIPTIONS[status]} for status in statuses}
