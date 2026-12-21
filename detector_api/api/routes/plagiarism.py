"""Routes de plagiat (Plagiarism.Free : recherche sur le Web public)."""
from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path

from detector_api.api.dependencies import (
    get_plagiarism_account,
    get_plagiarism_checker,
    get_plagiarism_quote,
    get_plagiarism_reports,
    read_uploaded_document,
)
from detector_api.api.routes._responses import FILE_ERRORS, TEXT_ERRORS, error_responses
from detector_api.api.schemas import FileResultResponse, PlagiarismRequest
from detector_api.application.documents import ExtractedDocument
from detector_api.domain.ports import (
    PlagiarismAccount,
    PlagiarismChecker,
    PlagiarismQuote,
    PlagiarismReports,
)

router = APIRouter(prefix="/plagiarism", tags=["Plagiat"])

_CHECK_DESCRIPTION = (
    "Plagiarism.Free recherche les passages du texte (au moins 15 mots) sur le Web public et compare "
    "les pages trouvées. Chaque appel consomme une des vérifications gratuites du jour ; s'il n'en "
    "reste plus, la vérification n'est pas lancée (**402**) au lieu de dépenser des crédits payants. "
    "L'API attend le résultat. Si elle dépasse le délai d'attente, la réponse est **202** avec un "
    "`check_id` à relire sur `GET /api/v1/plagiarism/checks/{check_id}`."
)


@router.post(
    "/preview",
    summary="Coût d'une vérification, sans la lancer",
    description=(
        "Nombre de mots, coût (vérification gratuite ou crédits) et vérifications gratuites restantes. "
        "Ne consomme rien."
    ),
    responses=error_responses(*TEXT_ERRORS),
)
async def preview_text(
    body: PlagiarismRequest,
    quote: PlagiarismQuote = Depends(get_plagiarism_quote),
) -> dict[str, Any]:
    return await quote.preview(body.text)


@router.post(
    "/check",
    summary="Rechercher le plagiat d'un texte sur le Web",
    description=_CHECK_DESCRIPTION,
    responses=error_responses(202, 402, *TEXT_ERRORS),
)
async def check_text(
    body: PlagiarismRequest,
    checker: PlagiarismChecker = Depends(get_plagiarism_checker),
) -> dict[str, Any]:
    return await checker.check(body.text)


@router.post(
    "/file",
    response_model=FileResultResponse,
    summary="Rechercher le plagiat d'un fichier sur le Web",
    description=(
        "Envoi en `multipart/form-data` avec le champ `file` (.txt, .md, .html, .docx, .pdf). "
        + _CHECK_DESCRIPTION
    ),
    responses=error_responses(202, 402, *FILE_ERRORS),
)
async def check_file(
    document: ExtractedDocument = Depends(read_uploaded_document),
    checker: PlagiarismChecker = Depends(get_plagiarism_checker),
) -> FileResultResponse:
    result = await checker.check(document.text)
    return FileResultResponse.model_validate({"file": document.summary(), "result": result})


@router.get(
    "/checks/{check_id}",
    summary="Relire une vérification de plagiat",
    description="Renvoie l'état ou le rapport d'une vérification déjà lancée (outil `get_check`).",
    responses=error_responses(*TEXT_ERRORS),
)
async def get_check(
    check_id: Annotated[str, Path(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_\-]+$")],
    reports: PlagiarismReports = Depends(get_plagiarism_reports),
) -> dict[str, Any]:
    return await reports.get_report(check_id)


@router.get(
    "/account",
    summary="Compte Plagiarism.Free",
    description="Forfait, crédits et vérifications gratuites restantes aujourd'hui (outil `get_account`).",
    responses=error_responses(502, 503, 504),
)
async def get_account(account: PlagiarismAccount = Depends(get_plagiarism_account)) -> dict[str, Any]:
    return await account.get_account()
