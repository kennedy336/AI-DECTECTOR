"""Analyse complète : détection d'IA et plagiat sur un même texte."""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable

from detector_api.domain.errors import DetectorAPIError
from detector_api.domain.models import AIDetectionOptions, AnalysisReport
from detector_api.domain.ports import AIDetector, PlagiarismChecker

AI_DETECTION = "ai_detection"
PLAGIARISM = "plagiarism"


class AnalysisService:
    """Lance les deux vérifications en parallèle et assemble un rapport.

    Le service ne dépend que des contrats ``AIDetector`` et ``PlagiarismChecker`` :
    il ignore tout de MCP, d'ai-detect et de Plagiarism.Free.
    """

    def __init__(self, ai_detector: AIDetector, plagiarism_checker: PlagiarismChecker) -> None:
        self._ai_detector = ai_detector
        self._plagiarism_checker = plagiarism_checker

    async def analyze(
        self,
        text: str,
        ai_options: AIDetectionOptions,
        *,
        include_plagiarism: bool = True,
    ) -> AnalysisReport:
        jobs: dict[str, Awaitable[dict[str, Any]]] = {
            AI_DETECTION: self._ai_detector.detect_text(text, ai_options),
        }
        skipped: list[str] = []
        if include_plagiarism:
            jobs[PLAGIARISM] = self._plagiarism_checker.check(text)
        else:
            skipped.append(PLAGIARISM)

        outcomes = await asyncio.gather(*jobs.values(), return_exceptions=True)
        results: dict[str, dict[str, Any]] = {}
        errors: dict[str, DetectorAPIError] = {}
        for part, outcome in zip(jobs, outcomes):
            if isinstance(outcome, DetectorAPIError):
                errors[part] = outcome
            elif isinstance(outcome, BaseException):
                raise outcome  # erreur imprévue : la laisser remonter telle quelle
            else:
                results[part] = outcome

        if not results:
            # Rien n'a abouti : on renvoie l'erreur de la première partie, avec son vrai statut.
            raise next(iter(errors.values()))

        return AnalysisReport(
            ai_detection=results.get(AI_DETECTION),
            plagiarism=results.get(PLAGIARISM),
            errors={part: error.to_dict() for part, error in errors.items()},
            skipped=skipped,
        )
