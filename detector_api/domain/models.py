"""Objets métier échangés entre la couche API, les services et les adaptateurs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_AI_MODEL = "gpttrace-150m"


@dataclass(frozen=True)
class AIDetectionOptions:
    """Options transmises au détecteur d'IA."""

    model: str = DEFAULT_AI_MODEL
    device: str = "auto"
    include_all_sentences: bool = False
    perplexity: bool = False


@dataclass(frozen=True)
class AnalysisReport:
    """Résultat d'une analyse complète (IA + plagiat).

    Une partie peut échouer sans faire échouer l'autre : son erreur est alors
    rangée dans ``errors`` sous le même nom que la partie.
    """

    ai_detection: dict[str, Any] | None = None
    plagiarism: dict[str, Any] | None = None
    errors: dict[str, dict[str, Any]] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
