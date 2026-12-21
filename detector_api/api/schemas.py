"""Schémas Pydantic des requêtes et des réponses HTTP."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from detector_api.domain.models import DEFAULT_AI_MODEL, AIDetectionOptions

MAX_TEXT_LENGTH = 200_000


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("le texte ne doit pas être vide ni contenir uniquement des espaces")
    return value


Text = Annotated[
    str,
    Field(min_length=1, max_length=MAX_TEXT_LENGTH),
    AfterValidator(_not_blank),
]


class _StrictModel(BaseModel):
    """Refuse les champs inconnus pour signaler tôt les fautes de frappe du client."""

    model_config = ConfigDict(extra="forbid")


# --- Requêtes -----------------------------------------------------------------


class AIDetectionOptionsSchema(_StrictModel):
    """Options de la détection d'IA (corps JSON, ou champs de formulaire pour un fichier)."""

    model: str = Field(
        default=DEFAULT_AI_MODEL,
        min_length=1,
        description="ID de modèle (voir GET /api/v1/ai-detection/models) "
        "ou jusqu'à cinq IDs séparés par des virgules pour un ensemble.",
    )
    device: Literal["auto", "cpu", "cuda"] = Field(
        default="auto", description="Processeur utilisé pour l'inférence."
    )
    include_all_sentences: bool = Field(
        default=False, description="Renvoyer le score de chaque phrase, pas seulement les phrases signalées."
    )
    perplexity: bool = Field(
        default=False, description="Ajouter la perplexité GPT-2 (environ 548 Mo téléchargés au premier usage)."
    )

    def to_domain(self) -> AIDetectionOptions:
        return AIDetectionOptions(
            model=self.model,
            device=self.device,
            include_all_sentences=self.include_all_sentences,
            perplexity=self.perplexity,
        )


class AIDetectionFormOptions(AIDetectionOptionsSchema):
    """Mêmes options, en champs de formulaire à côté du fichier envoyé.

    Le formulaire contient aussi le champ ``file`` (lu à part) : les champs en plus
    sont donc ignorés au lieu d'être refusés.
    """

    model_config = ConfigDict(extra="ignore")


class AnalysisFileOptions(AIDetectionFormOptions):
    """Champs de formulaire de l'analyse complète d'un fichier."""

    plagiarism: bool = Field(
        default=True,
        description="Vérifier aussi le plagiat (consomme une vérification Plagiarism.Free).",
    )


class AIDetectionRequest(AIDetectionOptionsSchema):
    text: Text = Field(description="Texte à analyser.")

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"text": "Voici le texte dont on veut savoir s'il a été écrit par une IA."}]
        },
    )


class PlagiarismRequest(_StrictModel):
    text: Text = Field(description="Texte à rechercher sur le Web public.")


class AnalysisRequest(_StrictModel):
    text: Text = Field(description="Texte à analyser.")
    plagiarism: bool = Field(
        default=True,
        description="Vérifier aussi le plagiat (consomme une vérification Plagiarism.Free).",
    )
    ai_detection: AIDetectionOptionsSchema = Field(
        default_factory=AIDetectionOptionsSchema,
        description="Options de la détection d'IA.",
    )


# --- Réponses -----------------------------------------------------------------


class FileInfo(BaseModel):
    filename: str
    characters: int = Field(description="Nombre de caractères du texte extrait.")
    words: int = Field(description="Nombre de mots du texte extrait.")


class FileResultResponse(BaseModel):
    file: FileInfo = Field(description="Fichier reçu et texte qui en a été extrait.")
    result: dict[str, Any] = Field(description="Résultat du service, identique à la route texte.")


class ErrorResponse(BaseModel):
    code: str = Field(description="Code stable, utilisable par le client pour réagir à l'erreur.")
    detail: Any = Field(description="Message lisible, ou liste d'erreurs de validation.")
    service: str | None = Field(default=None, description="Service concerné, s'il y en a un.")
    upstream: dict[str, Any] | None = Field(
        default=None, description="Réponse brute du serveur MCP (modèle en téléchargement)."
    )
    check_id: str | None = Field(
        default=None, description="Vérification de plagiat encore en cours : à relire plus tard."
    )


class AnalysisResponse(BaseModel):
    ai_detection: dict[str, Any] | None = Field(description="Résultat d'ai-detect, ou null en cas d'erreur.")
    plagiarism: dict[str, Any] | None = Field(
        description="Résultat de Plagiarism.Free, ou null s'il a échoué ou n'a pas été demandé."
    )
    errors: dict[str, ErrorResponse] = Field(
        default_factory=dict, description="Erreurs par partie (ai_detection, plagiarism)."
    )
    skipped: list[str] = Field(default_factory=list, description="Parties non exécutées.")
    file: FileInfo | None = Field(default=None, description="Fichier analysé (routes /file seulement).")


class ServiceHealthSchema(BaseModel):
    connected: bool
    error: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    services: dict[str, ServiceHealthSchema]
    supported_file_types: list[str] = Field(description="Extensions acceptées par les routes /file.")
