"""Route de santé : vérifie réellement que chaque serveur MCP répond (ping)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from detector_api.api.dependencies import get_container
from detector_api.api.schemas import HealthResponse, ServiceHealthSchema
from detector_api.container import ServiceContainer

router = APIRouter(tags=["Service"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="État de l'API et des serveurs MCP",
    description="Toujours 200 si l'API tourne ; `status` vaut `degraded` si un serveur MCP ne répond pas.",
)
async def health(container: ServiceContainer = Depends(get_container)) -> HealthResponse:
    reports = await container.health()
    return HealthResponse(
        status="ok" if all(report.connected for report in reports) else "degraded",
        services={
            report.name: ServiceHealthSchema(connected=report.connected, error=report.error)
            for report in reports
        },
        supported_file_types=list(container.document_reader.supported_extensions),
    )
