"""Conversion d'un résultat d'outil MCP en données Python."""
from __future__ import annotations

import json
from typing import Any


def result_field(result: Any, snake_name: str, camel_name: str) -> Any:
    """Lit un champ en snake_case (SDK MCP 2.x) ou en camelCase (SDK 1.x)."""
    if hasattr(result, snake_name):
        return getattr(result, snake_name)
    return getattr(result, camel_name, None)


def is_error(result: Any) -> bool:
    return bool(result_field(result, "is_error", "isError"))


def error_text(result: Any) -> str:
    """Texte d'erreur renvoyé par l'outil, ou chaîne vide."""
    return "\n".join(
        block.text for block in (getattr(result, "content", None) or []) if getattr(block, "text", None)
    )


def parse_tool_result(result: Any) -> Any:
    """Renvoie le contenu structuré s'il existe, sinon les blocs de contenu décodés.

    Un bloc texte contenant du JSON est décodé ; sinon il est rendu tel quel.
    Un seul bloc donne directement sa valeur, plusieurs blocs donnent une liste.
    """
    structured = result_field(result, "structured_content", "structuredContent")
    if structured is not None:
        return structured

    values = [_parse_block(block) for block in (getattr(result, "content", None) or [])]
    if not values:
        return None
    return values[0] if len(values) == 1 else values


def _parse_block(block: Any) -> Any:
    text = getattr(block, "text", None)
    if text is not None:
        try:
            return json.loads(text)
        except (TypeError, json.JSONDecodeError):
            return text
    if hasattr(block, "model_dump"):
        return block.model_dump(mode="json")
    return str(block)
