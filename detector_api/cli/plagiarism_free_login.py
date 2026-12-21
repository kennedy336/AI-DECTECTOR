"""Connexion unique à Plagiarism.Free (OAuth), à lancer une fois avant de démarrer l'API.

    python -m detector_api.cli.plagiarism_free_login           # se connecter
    python -m detector_api.cli.plagiarism_free_login --status  # voir l'état des jetons
    python -m detector_api.cli.plagiarism_free_login --logout  # supprimer les jetons

Le navigateur s'ouvre sur Plagiarism.Free : connectez-vous, puis cliquez sur « Allow ».
Les jetons sont enregistrés localement (dossier ``.oauth`` par défaut) et l'API les
rafraîchit ensuite toute seule.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from detector_api.config import load_settings
from detector_api.infrastructure.mcp_transport.http_auth import oauth_user_auth


async def _run(action: str) -> int:
    config = load_settings().plagiarism_free
    if config.api_key and action == "login":
        print("PLAGIARISM_FREE_API_KEY est défini : l'API utilisera cette clé, la connexion OAuth est inutile.")
        return 0

    auth = oauth_user_auth(config, interactive=(action == "login"))
    if action == "status":
        print(f"Jetons pour {config.url} : {await auth.status()}")
        return 0
    if action == "logout":
        revoked = await auth.delete_tokens()
        print("Jetons supprimés" + (" et révoqués." if revoked else " (révocation non confirmée)."))
        return 0

    print(f"Connexion à {config.url}...")
    print("Le navigateur va s'ouvrir : connectez-vous à Plagiarism.Free puis cliquez sur « Allow ».")
    await auth.authorize()
    print(f"Connexion réussie. Jetons enregistrés dans {config.oauth_store_dir}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Connexion OAuth à Plagiarism.Free")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true", help="afficher l'état des jetons enregistrés")
    group.add_argument("--logout", action="store_true", help="supprimer (et révoquer) les jetons")
    args = parser.parse_args(argv)
    action = "status" if args.status else "logout" if args.logout else "login"
    try:
        return asyncio.run(_run(action))
    except Exception as exc:  # noqa: BLE001 - message lisible pour une commande manuelle
        print(f"Échec : {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
