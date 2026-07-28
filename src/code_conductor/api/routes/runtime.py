"""Runtime catalog endpoints."""

from fastapi import APIRouter

from code_conductor.api.dependencies import StateDependency
from code_conductor.application.runtime import build_runtime_catalog
from code_conductor.domain.runtime import RuntimeCatalog

router = APIRouter(prefix="/api/v1/runtime", tags=["runtime"])


@router.get(
    "/catalog",
    response_model=RuntimeCatalog,
    summary="List validated provider, model and effort options",
)
async def get_runtime_catalog(state: StateDependency) -> RuntimeCatalog:
    health = await state.orchestrator.refresh_health()
    return build_runtime_catalog(state.config, health)
