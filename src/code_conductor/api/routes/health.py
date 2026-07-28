from fastapi import APIRouter
from sqlalchemy import text

from code_conductor.api.dependencies import StateDependency
from code_conductor.api.schemas import ProviderHealthView, ReadinessResponse

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness: the process is up")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness: storage answers and providers are probed",
)
async def readiness(state: StateDependency) -> ReadinessResponse:
    """Report what the process can actually do right now.

    Readiness deliberately does not fail when a provider is unavailable:
    CodeConductor is still usable with a subset of providers, and with none it
    can still serve stored runs.
    """
    database_ready = True

    try:
        async with state.database.unit_of_work() as uow:
            await uow.session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - readiness reports, it does not raise
        database_ready = False

    health = await state.orchestrator.refresh_health(force=True)

    return ReadinessResponse(
        status="ready" if database_ready else "degraded",
        database=database_ready,
        providers=tuple(
            ProviderHealthView(
                provider=entry.provider,
                installed=entry.installed,
                authenticated=entry.authenticated,
                version=entry.version,
                available_models=entry.available_models,
                limitations=entry.limitations,
            )
            for entry in health.values()
        ),
    )
