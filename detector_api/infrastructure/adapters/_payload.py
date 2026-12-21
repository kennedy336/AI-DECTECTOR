"""Outils communs aux adaptateurs."""
from __future__ import annotations

from typing import Any


def as_object(value: Any) -> dict[str, Any]:
    """Garantit une réponse JSON de type objet, même si l'outil renvoie autre chose."""
    if isinstance(value, dict):
        return value
    return {"result": value}
