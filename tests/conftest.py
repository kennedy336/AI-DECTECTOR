from __future__ import annotations

from typing import Any, Callable, Iterator, Mapping

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from detector_api.api.application import create_app
from detector_api.application.analysis import AnalysisService
from detector_api.application.documents import DocumentReader
from detector_api.config import Settings
from detector_api.container import ServiceContainer
from detector_api.infrastructure.adapters import AIDetectAdapter, PlagiarismFreeAdapter
from detector_api.infrastructure.file_extraction import default_text_extractor
from tests.fakes import FakeConnection

AI_RESULT = {"status": "ok", "verdict": "likely_human", "mean_ai_pct": 12.5}
# Formes relevées sur le vrai serveur Plagiarism.Free (raccourcies).
PLAGIARISM_RESULT = {
    "check_id": "chk_123",
    "status": "done",
    "word_count": 10,
    "similarity_pct": 42,
    "matched_sources": [{"n": 1, "url": "https://exemple.org/page", "pct_of_text": 42}],
    "matched_passages": [],
}
FREE_PREVIEW = {
    "confirmation_required": True,
    "word_count": 10,
    "cost_credits": 0,
    "cost": "One of today's free checks. No credits are used.",
    "free_checks_left_today": 7,
}
PAID_PREVIEW = {
    "confirmation_required": True,
    "word_count": 10,
    "cost_credits": 1,
    "cost": "1 credit.",
    "free_checks_left_today": 0,
}
ACCOUNT_RESULT = {"plan": "free", "free_checks_left_today": 7}


def check_tool(preview: dict[str, Any], result: dict[str, Any]) -> Callable[[Mapping[str, Any]], Any]:
    """``check_plagiarism`` : aperçu sans ``confirm``, lancement avec ``confirm=true``."""
    return lambda arguments: result if arguments.get("confirm") else preview
MAX_UPLOAD_BYTES = 64 * 1024


def default_ai_handlers() -> dict[str, Any]:
    return {
        "detect_ai_text": AI_RESULT,
        "list_models": {"default": "gpttrace-150m", "models": {"gpttrace-150m": {}}},
    }


def default_plagiarism_handlers() -> dict[str, Any]:
    return {
        "check_plagiarism": check_tool(FREE_PREVIEW, PLAGIARISM_RESULT),
        "get_check": PLAGIARISM_RESULT,
        "get_account": ACCOUNT_RESULT,
    }


def build_app(
    *,
    ai_handlers: Mapping[str, Any] | None = None,
    plagiarism_handlers: Mapping[str, Any] | None = None,
    ai_start_error: str | None = None,
    plagiarism_start_error: str | None = None,
    max_wait: float = 5.0,
) -> tuple[FastAPI, dict[str, FakeConnection]]:
    """Application réelle, mais branchée sur des doublures des deux serveurs MCP."""
    ai = FakeConnection("ai-detect", ai_handlers or default_ai_handlers(), start_error=ai_start_error)
    plagiarism = FakeConnection(
        "plagiarism-free",
        plagiarism_handlers or default_plagiarism_handlers(),
        start_error=plagiarism_start_error,
    )

    def build(_: Settings) -> ServiceContainer:
        detector = AIDetectAdapter(ai)
        checker = PlagiarismFreeAdapter(plagiarism, poll_interval=0.01, max_wait=max_wait)
        return ServiceContainer(
            connections=[ai, plagiarism],
            ai_detector=detector,
            ai_model_catalog=detector,
            plagiarism_checker=checker,
            plagiarism_quote=checker,
            plagiarism_reports=checker,
            plagiarism_account=checker,
            analysis_service=AnalysisService(detector, checker),
            document_reader=DocumentReader(default_text_extractor(), MAX_UPLOAD_BYTES),
        )

    app = create_app(Settings.from_env({}), container_factory=build)
    return app, {"ai-detect": ai, "plagiarism-free": plagiarism}


@pytest.fixture
def make_client() -> Iterator[Callable[..., TestClient]]:
    """Fabrique des clients HTTP démarrés ; ils sont arrêtés à la fin du test."""
    clients: list[TestClient] = []

    def factory(**options: Any) -> TestClient:
        app, fakes = build_app(**options)
        client = TestClient(app)
        client.__enter__()  # déclenche le cycle de vie (démarrage des connexions)
        client.fakes = fakes  # type: ignore[attr-defined]
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)
