"""Authentification auprès d'un serveur MCP distant (Streamable HTTP).

Deux modes, choisis par la configuration :

* **OAuth** (par défaut) : l'utilisateur se connecte une fois dans son navigateur avec
  ``python -m detector_api.cli.plagiarism_free_login`` ; les jetons sont enregistrés dans
  un fichier local et rafraîchis automatiquement par le SDK MCP. L'API elle-même n'ouvre
  jamais de navigateur : si aucun jeton n'est valide, l'appel échoue avec un message clair.
* **Clé d'API** : envoyée telle quelle dans l'en-tête ``Authorization: Bearer``.
"""
from __future__ import annotations

from typing import Awaitable, Callable

import httpx2
from mcp.client.oauth import BearerAuth, FileOAuthStore, OAuthApp, UserAuth, authorize_in_browser

from detector_api.config import HttpMCPServerConfig

OAUTH_CLIENT_NAME = "Carlo Detector API"
OAUTH_USER_ID = "local"


def build_http_auth(config: HttpMCPServerConfig) -> httpx2.Auth:
    """Authentification utilisée par l'API pendant son fonctionnement (jamais interactive)."""
    if config.api_key:
        return BearerAuth(config.api_key)
    return oauth_user_auth(config, interactive=False)


def oauth_user_auth(config: HttpMCPServerConfig, *, interactive: bool) -> UserAuth:
    """Jetons OAuth de l'utilisateur local pour ce serveur.

    ``interactive=True`` (commande de connexion) ouvre le navigateur si besoin ;
    ``interactive=False`` (API) lève ``AuthorizationRequiredError`` à la place.
    """
    handler: Callable[..., Awaitable[None]] | None = authorize_in_browser if interactive else None
    app = OAuthApp(
        OAUTH_CLIENT_NAME,
        store=FileOAuthStore(config.oauth_store_dir, encryption_key=config.oauth_encryption_key),
        authorization_handler=handler,
    )
    return app.auth(config.url, user_id=OAUTH_USER_ID)
