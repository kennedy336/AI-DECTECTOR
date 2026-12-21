"""Routes d'analyse complète : détection d'IA et plagiat en un seul appel."""
from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Form

from detector_api.api.dependencies import get_analysis_service, read_uploaded_document
from detector_api.api.routes._responses import FILE_ERRORS, TEXT_ERRORS, error_responses
from detector_api.api.schemas import AnalysisFileOptions, AnalysisRequest, AnalysisResponse
from detector_api.application.analysis import AnalysisService
from detector_api.application.documents import ExtractedDocument

router = APIRouter(prefix="/analysis", tags=["Analyse complète"])

_DESCRIPTION = (
    "Lance en parallèle la détection d'IA (ai-detect) et, si `plagiarism` vaut true, la recherche "
    "de plagiat sur le Web (Plagiarism.Free). Si une seule partie échoue, la réponse est 200 avec "
    "l'erreur dans `errors` ; si tout échoue, le statut d'erreur correspondant est renvoyé."
)


@router.post(
    "",
    response_model=AnalysisResponse,
    summary="Détecter l'IA et le plagiat dans un texte",
    description=_DESCRIPTION,
    responses=error_responses(*TEXT_ERRORS),
)
async def analyze_text(
    body: AnalysisRequest,
    service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisResponse:
    report = await service.analyze(
        body.text, body.ai_detection.to_domain(), include_plagiarism=body.plagiarism
    )
    return AnalysisResponse.model_validate(asdict(report))


@router.post(
    "/file",
    response_model=AnalysisResponse,
    summary="Détecter l'IA et le plagiat dans un fichier",
    description=(
        "Envoi en `multipart/form-data` : le champ `file` (.txt, .md, .html, .docx, .pdf), "
        "`plagiarism` et les options de détection d'IA comme champs de formulaire. " + _DESCRIPTION
    ),
    responses=error_responses(*FILE_ERRORS),
)
async def analyze_file(
    options: Annotated[AnalysisFileOptions, Form()],
    document: ExtractedDocument = Depends(read_uploaded_document),
    service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisResponse:
    report = await service.analyze(
        document.text, options.to_domain(), include_plagiarism=options.plagiarism
    )
    return AnalysisResponse.model_validate({**asdict(report), "file": document.summary()})
