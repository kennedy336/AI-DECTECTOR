"""Configuration lue depuis les variables d'environnement et le fichier ``.env``.

Chaque service a son propre préfixe (``AI_DETECT_MCP_`` et ``PLAGIARISM_FREE_``),
ce qui permet de régler l'un sans toucher à l'autre.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


class ConfigurationError(RuntimeError):
    """Une variable d'environnement a une valeur invalide."""


@dataclass(frozen=True)
class MCPServerConfig:
    """Paramètres de lancement d'un serveur MCP en ``stdio``."""

    name: str
    command: str
    args: tuple[str, ...] = ()
    extra_env: Mapping[str, str] = field(default_factory=dict)
    inherit_env: bool = False
    cwd: str | None = None
    startup_timeout: float = 60.0
    call_timeout: float = 120.0

    def build_env(self, base: Mapping[str, str] | None = None) -> dict[str, str] | None:
        """Environnement du processus enfant.

        Le SDK MCP ne transmet par défaut qu'une courte liste de variables sûres
        (``PATH``...). ``inherit_env`` transmet tout l'environnement de l'API, ce
        qui est nécessaire pour que ``HF_TOKEN`` parvienne à ai-detect.
        """
        if self.inherit_env:
            source = os.environ if base is None else base
            return {**source, **self.extra_env}
        return dict(self.extra_env) or None


@dataclass(frozen=True)
class HttpMCPServerConfig:
    """Paramètres d'un serveur MCP distant joint en Streamable HTTP."""

    name: str
    url: str
    api_key: str | None = field(default=None, repr=False)
    oauth_store_dir: Path = PROJECT_ROOT / ".oauth"
    oauth_encryption_key: str | None = field(default=None, repr=False)
    startup_timeout: float = 30.0
    call_timeout: float = 60.0


@dataclass(frozen=True)
class PlagiarismCheckConfig:
    """Attente du résultat d'une vérification de plagiat (elle tourne en arrière-plan)."""

    poll_interval: float = 3.0
    max_wait: float = 240.0
    # False : l'API ne lance que des vérifications gratuites et refuse celles qui coûtent des crédits.
    allow_credits: bool = False


@dataclass(frozen=True)
class FileUploadConfig:
    """Limites des fichiers envoyés à l'API."""

    max_bytes: int = 10 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    """Configuration complète de l'application."""

    ai_detect: MCPServerConfig
    plagiarism_free: HttpMCPServerConfig
    plagiarism_check: PlagiarismCheckConfig = field(default_factory=PlagiarismCheckConfig)
    uploads: FileUploadConfig = field(default_factory=FileUploadConfig)
    cors_allow_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        return cls(
            ai_detect=_server_config(
                env,
                prefix="AI_DETECT_MCP",
                name="ai-detect",
                default_command="ai-detect-mcp",
                default_args=(),
                default_inherit_env=True,
                default_call_timeout=300.0,
            ),
            plagiarism_free=HttpMCPServerConfig(
                name="plagiarism-free",
                url=(env.get("PLAGIARISM_FREE_MCP_URL") or "https://plagiarism.free/mcp").strip(),
                api_key=(env.get("PLAGIARISM_FREE_API_KEY") or "").strip() or None,
                oauth_store_dir=Path(
                    (env.get("PLAGIARISM_FREE_OAUTH_DIR") or "").strip() or PROJECT_ROOT / ".oauth"
                ),
                oauth_encryption_key=(env.get("PLAGIARISM_FREE_OAUTH_ENCRYPTION_KEY") or "").strip()
                or None,
                startup_timeout=_positive_float(env, "PLAGIARISM_FREE_STARTUP_TIMEOUT", 30.0),
                call_timeout=_positive_float(env, "PLAGIARISM_FREE_CALL_TIMEOUT", 60.0),
            ),
            plagiarism_check=PlagiarismCheckConfig(
                poll_interval=_positive_float(env, "PLAGIARISM_FREE_POLL_INTERVAL", 3.0),
                max_wait=_positive_float(env, "PLAGIARISM_FREE_MAX_WAIT", 240.0),
                allow_credits=_bool(env, "PLAGIARISM_FREE_ALLOW_CREDITS", False),
            ),
            uploads=FileUploadConfig(
                max_bytes=int(_positive_float(env, "MAX_UPLOAD_MB", 10.0) * 1024 * 1024),
            ),
            cors_allow_origins=_csv(env.get("CORS_ALLOW_ORIGINS", "")),
        )


def load_settings() -> Settings:
    """Charge ``.env`` sans écraser les variables déjà définies, puis lit la configuration."""
    load_dotenv(ENV_FILE, override=False)
    return Settings.from_env()


def _server_config(
    env: Mapping[str, str],
    *,
    prefix: str,
    name: str,
    default_command: str,
    default_args: tuple[str, ...],
    default_inherit_env: bool,
    default_call_timeout: float,
) -> MCPServerConfig:
    return MCPServerConfig(
        name=name,
        command=(env.get(f"{prefix}_COMMAND") or default_command).strip(),
        args=tuple(_json_string_list(env, f"{prefix}_ARGS", default_args)),
        extra_env=_json_string_dict(env, f"{prefix}_ENV"),
        inherit_env=_bool(env, f"{prefix}_INHERIT_ENV", default_inherit_env),
        cwd=(env.get(f"{prefix}_CWD") or "").strip() or None,
        startup_timeout=_positive_float(env, f"{prefix}_STARTUP_TIMEOUT", 60.0),
        call_timeout=_positive_float(env, f"{prefix}_CALL_TIMEOUT", default_call_timeout),
    )


def _json(env: Mapping[str, str], key: str) -> Any:
    raw = env.get(key)
    if raw is None or not raw.strip():
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"{key} doit contenir du JSON valide : {exc}") from exc


def _json_string_list(env: Mapping[str, str], key: str, default: tuple[str, ...]) -> list[str]:
    value = _json(env, key)
    if value is None:
        return list(default)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigurationError(f"{key} doit être un tableau JSON de chaînes, ex. [\"-y\", \"paquet\"]")
    return value


def _json_string_dict(env: Mapping[str, str], key: str) -> dict[str, str]:
    value = _json(env, key)
    if value is None:
        return {}
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        raise ConfigurationError(f"{key} doit être un objet JSON dont les valeurs sont des chaînes")
    return value


def _bool(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw = (env.get(key) or "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE_VALUES:
        return True
    if raw in _FALSE_VALUES:
        return False
    raise ConfigurationError(f"{key} doit valoir true ou false")


def _positive_float(env: Mapping[str, str], key: str, default: float) -> float:
    raw = (env.get(key) or "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{key} doit être un nombre de secondes") from exc
    if value <= 0:
        raise ConfigurationError(f"{key} doit être strictement positif")
    return value


def _csv(raw: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in raw.split(",") if item.strip())
