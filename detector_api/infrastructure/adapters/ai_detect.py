"""Adaptateur vers le serveur MCP ai-detect, limité à la détection de texte IA.

Seuls deux outils sont utilisés : ``detect_ai_text`` et ``list_models``. Les
autres outils d'ai-detect (fichiers, URL, tableau de bord...) ne sont pas exposés.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

from detector_api.domain.errors import ModelNotReadyError
from detector_api.domain.models import AIDetectionOptions
from detector_api.infrastructure.adapters._payload import as_object
from detector_api.infrastructure.mcp_transport import ToolCaller

DETECT_TEXT_TOOL = "detect_ai_text"
LIST_MODELS_TOOL = "list_models"
_NOT_READY_STATUSES = {"downloading", "failed"}


class AIDetectAdapter:
    """Implémente ``AIDetector`` et ``AIModelCatalog`` avec ai-detect."""

    def __init__(self, caller: ToolCaller) -> None:
        self._caller = caller

    async def detect_text(self, text: str, options: AIDetectionOptions) -> dict[str, Any]:
        result = as_object(
            await self._caller.call_tool(DETECT_TEXT_TOOL, {"text": text, **asdict(options)})
        )
        self._raise_if_model_not_ready(result)
        return result

    async def list_models(self) -> dict[str, Any]:
        return as_object(await self._caller.call_tool(LIST_MODELS_TOOL, {}))

    def _raise_if_model_not_ready(self, result: dict[str, Any]) -> None:
        """ai-detect répond tout de suite ``status: downloading`` si le modèle manque."""
        status = result.get("status")
        if result.get("ready") is False and status in _NOT_READY_STATUSES:
            raise ModelNotReadyError(
                str(result.get("message") or "Le modèle de détection n'est pas encore prêt"),
                service=self._caller.name,
                failed=status == "failed",
                payload=result,
            )
