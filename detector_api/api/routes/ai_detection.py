"""Routes de détection de texte généré par IA (serveur ai-detect)."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form

from detector_api.api.dependencies import get_ai_detector, get_ai_model_catalog, read_uploaded_document
from detector_api.api.routes._responses import FILE_ERRORS, TEXT_ERRORS, error_responses
from detector_api.api.schemas import AIDetectionFormOptions, AIDetectionRequest, FileResultResponse
from detector_api.application.documents import ExtractedDocument
from detector_api.domain.ports import AIDetector, AIModelCatalog

router = APIRouter(prefix="/ai-detection", tags=["Détection d'IA"])


@router.post(
    "/text",
    summary="Détecter si un texte a été généré par une IA",
    description="Transmet le texte à l'outil `detect_ai_text` d'ai-detect et renvoie son résultat tel quel.",
    responses=error_responses(*TEXT_ERRORS),
)
async def detect_text(
    body: AIDetectionRequest,
    detector: AIDetector = Depends(get_ai_detector),
) -> dict[str, Any]:
    return await detector.detect_text(body.text, body.to_domain())


@router.post(
    "/file",
    response_model=FileResultResponse,
    summary="Détecter si un fichier a été généré par une IA",
    description=(
        "Envoi en `multipart/form-data` : le champ `file` (.txt, .md, .html, .docx, .pdf) et, "
        "si besoin, les options de détection comme champs de formulaire. Le texte est extrait "
        "par l'API puis analysé comme sur `/text`."
    ),
    responses=error_responses(*FILE_ERRORS),
)
async def detect_file(
    options: Annotated[AIDetectionFormOptions, Form()],
    document: ExtractedDocument = Depends(read_uploaded_document),
    detector: AIDetector = Depends(get_ai_detector),
) -> FileResultResponse:
    result = await detector.detect_text(document.text, options.to_domain())
    return FileResultResponse.model_validate({"file": document.summary(), "result": result})


@router.get(
    "/models",
    summary="Lister les modèles de détection d'IA",
    description="Renvoie le résultat de l'outil `list_models` d'ai-detect (taille, état de téléchargement...).",
    responses=error_responses(502, 503, 504),
)
async def list_models(catalog: AIModelCatalog = Depends(get_ai_model_catalog)) -> dict[str, Any]:
    return await catalog.list_models()
