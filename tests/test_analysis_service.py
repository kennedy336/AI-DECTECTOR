"""Tests du service d'analyse, isolé de FastAPI et de MCP."""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from detector_api.application.analysis import AnalysisService
from detector_api.domain.errors import ServiceUnavailableError, UpstreamToolError
from detector_api.domain.models import AIDetectionOptions


class StubDetector:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome

    async def detect_text(self, text: str, options: AIDetectionOptions) -> dict[str, Any]:
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


class StubChecker:
    def __init__(self, outcome: Any) -> None:
        self.outcome = outcome
        self.called = False

    async def check(self, text: str) -> dict[str, Any]:
        self.called = True
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def analyze(detector, checker, include_plagiarism=True):
    service = AnalysisService(detector, checker)
    return asyncio.run(
        service.analyze("texte", AIDetectionOptions(), include_plagiarism=include_plagiarism)
    )


def test_both_parts_succeed():
    report = analyze(StubDetector({"ai": 1}), StubChecker({"score_pct": 0}))

    assert report.ai_detection == {"ai": 1}
    assert report.plagiarism == {"score_pct": 0}
    assert report.errors == {}


def test_plagiarism_can_be_skipped():
    checker = StubChecker({"score_pct": 0})

    report = analyze(StubDetector({"ai": 1}), checker, include_plagiarism=False)

    assert report.skipped == ["plagiarism"]
    assert checker.called is False


def test_partial_failure_is_reported_per_part():
    report = analyze(
        StubDetector(UpstreamToolError("modèle inconnu", service="ai-detect")),
        StubChecker({"score_pct": 0}),
    )

    assert report.ai_detection is None
    assert report.plagiarism == {"score_pct": 0}
    assert report.errors["ai_detection"]["code"] == "tool_error"


def test_total_failure_raises_the_first_error():
    with pytest.raises(ServiceUnavailableError, match="ai-detect absent"):
        analyze(
            StubDetector(ServiceUnavailableError("ai-detect absent", service="ai-detect")),
            StubChecker(ServiceUnavailableError("non connecté", service="plagiarism-free")),
        )


def test_unexpected_errors_are_not_hidden():
    with pytest.raises(RuntimeError, match="bogue"):
        analyze(StubDetector(RuntimeError("bogue")), StubChecker({"score_pct": 0}))
