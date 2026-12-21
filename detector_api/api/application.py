"""Construction de l'application FastAPI."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator, Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from detector_api import __version__
from detector_api.api.error_handlers import register_error_handlers
from detector_api.api.routes import ai_detection, analysis, health, plagiarism
from detector_api.config import Settings, load_settings
from detector_api.container import ServiceContainer, build_container

API_PREFIX = "/api/v1"

DESCRIPTION = """
API HTTP/JSON qui réunit deux serveurs MCP :

* **ai-detect** pour détecter les textes générés par IA ;
* **Plagiarism.Free** pour rechercher le plagiat sur le Web public.

Chaque analyse accepte un texte (JSON) ou un fichier (routes `/file` : .txt, .md, .html, .docx, .pdf).
Les scores sont des indices, pas des preuves.
"""


def create_app(
    settings: Settings | None = None,
    container_factory: Callable[[Settings], ServiceContainer] = build_container,
) -> FastAPI:
    """Crée l'application.

    ``container_factory`` permet d'injecter d'autres implémentations (par exemple
    des doublures dans les tests) sans modifier le code de l'application.
    """
    resolved_settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        container = container_factory(resolved_settings)
        await container.start()
        app.state.container = container
        try:
            yield
        finally:
            await container.stop()

    app = FastAPI(
        title="Détection d'IA et de plagiat",
        description=DESCRIPTION,
        version=__version__,
        lifespan=lifespan,
    )

    if resolved_settings.cors_allow_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(resolved_settings.cors_allow_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "Authorization"],
        )

    register_error_handlers(app)
    app.include_router(health.router)
    for router in (ai_detection.router, plagiarism.router, analysis.router):
        app.include_router(router, prefix=API_PREFIX)
    return app
