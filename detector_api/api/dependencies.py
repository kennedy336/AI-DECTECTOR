"""Dépendances FastAPI : chaque route reçoit seulement le contrat dont elle a besoin."""
from __future__ import annotations

from fastapi import Depends, Request, UploadFile

from detector_api.application.analysis import AnalysisService
from detector_api.application.documents import DocumentReader, ExtractedDocument
from detector_api.container import ServiceContainer
from detector_api.domain.errors import FileTooLargeError
from detector_api.domain.ports import (
    AIDetector,
    AIModelCatalog,
    PlagiarismAccount,
    PlagiarismChecker,
    PlagiarismQuote,
    PlagiarismReports,
)

_READ_CHUNK_BYTES = 1024 * 1024


def get_container(request: Request) -> ServiceContainer:
    return request.app.state.container


def get_ai_detector(request: Request) -> AIDetector:
    return get_container(request).ai_detector


def get_ai_model_catalog(request: Request) -> AIModelCatalog:
    return get_container(request).ai_model_catalog


def get_plagiarism_checker(request: Request) -> PlagiarismChecker:
    return get_container(request).plagiarism_checker


def get_plagiarism_quote(request: Request) -> PlagiarismQuote:
    return get_container(request).plagiarism_quote


def get_plagiarism_reports(request: Request) -> PlagiarismReports:
    return get_container(request).plagiarism_reports


def get_plagiarism_account(request: Request) -> PlagiarismAccount:
    return get_container(request).plagiarism_account


def get_analysis_service(request: Request) -> AnalysisService:
    return get_container(request).analysis_service


def get_document_reader(request: Request) -> DocumentReader:
    return get_container(request).document_reader


async def read_uploaded_document(
    file: UploadFile,
    reader: DocumentReader = Depends(get_document_reader),
) -> ExtractedDocument:
    """Lit le fichier envoyé (sans dépasser la limite de taille) et en extrait le texte."""
    content = bytearray()
    while chunk := await file.read(_READ_CHUNK_BYTES):
        content.extend(chunk)
        if len(content) > reader.max_bytes:
            raise FileTooLargeError(
                f"Le fichier dépasse la taille maximale de {reader.max_bytes // (1024 * 1024)} Mo"
            )
    return reader.read(file.filename or "", bytes(content))
