"""Run endpoints."""

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from code_conductor.api.dependencies import AppState, StateDependency
from code_conductor.api.schemas import (
    ApprovalView,
    ArtifactView,
    CancelRequest,
    CreateRunRequest,
    ErrorResponse,
    EventView,
    PendingApproval,
    RunDetail,
    RunExecutionConfigurationView,
    RunState,
    RunSummary,
    StepView,
    UpdateExecutionConfigurationRequest,
    UsageEntry,
    UsageReport,
)
from code_conductor.api.sse import event_stream, parse_cursor
from code_conductor.application.orchestrator import OrchestrationError
from code_conductor.application.runtime import RuntimeConfigurationError
from code_conductor.domain.enums import ExecutionMode, ModelTier, WorkflowStatus
from code_conductor.domain.runtime import RunStageProfile
from code_conductor.domain.state import WorkflowState
from code_conductor.persistence.repositories import WorkflowNotFoundError

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])

NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorResponse, "description": "The run does not exist."}
}


async def _require_run(state: AppState, run_id: UUID) -> WorkflowState:
    try:
        return await state.orchestrator.state(run_id)
    except WorkflowNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "run_not_found", "message": str(error)},
        ) from error


@router.post(
    "",
    response_model=RunSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a run from an informal request",
)
async def create_run(payload: CreateRunRequest, state: StateDependency) -> RunSummary:
    repository = Path(payload.repository_path) if payload.repository_path else None

    if repository is not None and not repository.is_dir():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "repository_not_found",
                "message": f"{repository} is not a directory.",
            },
        )

    try:
        run = await state.orchestrator.create_run(
            user_request=payload.user_request,
            repository_path=repository,
            max_attempts=payload.max_attempts,
            execution_configuration=payload.execution_configuration,
        )
    except RuntimeConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "invalid_execution_configuration",
                "message": str(error),
            },
        ) from error

    if payload.autostart:
        # Driving a run launches provider CLIs that take minutes, so it never
        # happens inside the request.
        state.schedule(run.workflow_id, state.orchestrator.drive(run.workflow_id))

    return RunSummary.of(run)


@router.get("", response_model=list[RunSummary], summary="List runs")
async def list_runs(
    state: StateDependency,
    run_status: Annotated[WorkflowStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[RunSummary]:
    async with state.database.unit_of_work() as uow:
        runs = await uow.repositories.workflows.list(
            status=run_status,
            limit=limit,
            offset=offset,
        )

    return [RunSummary.of(run) for run in runs]


@router.get(
    "/{run_id}",
    response_model=RunDetail,
    responses=NOT_FOUND,
    summary="Read a run and every report it produced",
)
async def get_run(run_id: UUID, state: StateDependency) -> RunDetail:
    run = await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        user_request = await uow.repositories.workflows.get_user_request(run_id)
        git_context = await uow.repositories.workflows.git_context(run_id)
        profiles = await uow.repositories.execution_profiles.list_for(run_id)

    configuration = _configuration_view(profiles)
    return RunDetail.build(
        run,
        user_request=user_request,
        git_context=git_context,
        execution_configuration=configuration,
    )


def _configuration_view(
    profiles: tuple[RunStageProfile, ...],
) -> RunExecutionConfigurationView:
    mode = profiles[0].mode if profiles else ExecutionMode.AUTOMATIC
    return RunExecutionConfigurationView(mode=mode, stage_profiles=profiles)


@router.get(
    "/{run_id}/execution-configuration",
    response_model=RunExecutionConfigurationView,
    responses=NOT_FOUND,
    summary="Read the immutable execution configuration",
)
async def get_execution_configuration(
    run_id: UUID, state: StateDependency
) -> RunExecutionConfigurationView:
    await _require_run(state, run_id)
    profiles = await state.orchestrator.execution_profiles(run_id)
    return _configuration_view(profiles)


@router.put(
    "/{run_id}/execution-configuration",
    response_model=RunExecutionConfigurationView,
    responses=NOT_FOUND,
    summary="Replace execution configuration before the run starts",
)
async def update_execution_configuration(
    run_id: UUID,
    payload: UpdateExecutionConfigurationRequest,
    state: StateDependency,
) -> RunExecutionConfigurationView:
    await _require_run(state, run_id)
    try:
        profiles = await state.orchestrator.update_execution_configuration(
            run_id, payload.execution_configuration
        )
    except RuntimeConfigurationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "invalid_execution_configuration",
                "message": str(error),
            },
        ) from error
    except OrchestrationError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "execution_configuration_locked", "message": str(error)},
        ) from error
    return _configuration_view(profiles)


@router.get(
    "/{run_id}/state",
    response_model=RunState,
    responses=NOT_FOUND,
    summary="Read the current stage, active agent and step history",
)
async def get_run_state(run_id: UUID, state: StateDependency) -> RunState:
    run = await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        steps = await uow.repositories.steps.list_for(run_id)
        active = await uow.repositories.steps.current(run_id)

    pending = run.pending_approval

    return RunState(
        run_id=run.workflow_id,
        status=run.status,
        current_stage=run.current_stage,
        attempt=run.attempt,
        max_attempts=run.max_attempts,
        active_step=StepView.of(active) if active else None,
        steps=tuple(StepView.of(step) for step in steps),
        pending_approval=(
            None
            if pending is None
            else PendingApproval(
                approval_id=pending.approval_id,
                approval_type=pending.approval_type,
                stage=pending.stage,
                message=pending.message,
                artifact_ids=pending.artifact_ids,
                requested_at=pending.requested_at,
            )
        ),
    )


@router.get(
    "/{run_id}/events",
    response_model=list[EventView],
    responses=NOT_FOUND,
    summary="Read persisted events",
)
async def list_events(
    run_id: UUID,
    state: StateDependency,
    after: Annotated[
        int, Query(ge=0, description="Return events after this sequence")
    ] = 0,
    limit: Annotated[int, Query(ge=1, le=2_000)] = 500,
) -> list[EventView]:
    await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        events = await uow.repositories.events.list_for(
            run_id,
            after_sequence=after,
            limit=limit,
        )

    return [EventView.of(event) for event in events]


@router.get(
    "/{run_id}/events/stream",
    responses=NOT_FOUND,
    summary="Follow events over Server-Sent Events",
)
async def stream_events(
    run_id: UUID,
    request: Request,
    state: StateDependency,
    after: Annotated[int | None, Query(ge=0)] = None,
) -> StreamingResponse:
    await _require_run(state, run_id)
    cursor = parse_cursor(request.headers.get("last-event-id"), after)

    return StreamingResponse(
        event_stream(state, run_id, cursor=cursor),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            # Proxies that buffer would defeat the point of a live stream.
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get(
    "/{run_id}/artifacts",
    response_model=list[ArtifactView],
    responses=NOT_FOUND,
    summary="List the artifacts a run produced",
)
async def list_artifacts(run_id: UUID, state: StateDependency) -> list[ArtifactView]:
    await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        artifacts = await uow.repositories.artifacts.list_for(run_id)

    return [ArtifactView.of(artifact) for artifact in artifacts]


@router.get(
    "/{run_id}/approvals",
    response_model=list[ApprovalView],
    responses=NOT_FOUND,
    summary="List every gate, decided or open",
)
async def list_approvals(run_id: UUID, state: StateDependency) -> list[ApprovalView]:
    await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        rows = await uow.repositories.approvals.list_detailed(run_id)

    return [ApprovalView.of(row) for row in rows]


@router.get(
    "/{run_id}/usage",
    response_model=UsageReport,
    responses=NOT_FOUND,
    summary="Read what the run consumed and the limits it is measured against",
)
async def get_usage(run_id: UUID, state: StateDependency) -> UsageReport:
    await _require_run(state, run_id)

    async with state.database.unit_of_work() as uow:
        rows = await uow.repositories.usage.rows_for(run_id)

    budget = state.config.budgets.per_run
    costs = [row.cost_usd for row in rows if row.cost_usd is not None]

    return UsageReport(
        run_id=run_id,
        provider_calls=len(rows),
        premium_calls=sum(1 for row in rows if row.tier == ModelTier.PREMIUM.value),
        failures=sum(1 for row in rows if not row.succeeded),
        maximum_provider_calls=budget.maximum_provider_calls,
        maximum_premium_calls=budget.maximum_premium_calls,
        total_input_tokens=sum(row.input_tokens or 0 for row in rows),
        total_output_tokens=sum(row.output_tokens or 0 for row in rows),
        total_duration_ms=sum(row.duration_ms for row in rows),
        # None rather than zero: no reported cost is not the same as free.
        total_cost_usd=sum(costs) if costs else None,
        entries=tuple(UsageEntry.of(row) for row in rows),
    )


@router.post(
    "/{run_id}/cancel",
    response_model=RunSummary,
    responses=NOT_FOUND,
    summary="Cancel a run and stop any provider process it started",
)
async def cancel_run(
    run_id: UUID,
    payload: CancelRequest,
    state: StateDependency,
) -> RunSummary:
    await _require_run(state, run_id)
    cancelled = await state.orchestrator.cancel(run_id, reason=payload.reason)

    return RunSummary.of(cancelled)


@router.post(
    "/{run_id}/resume",
    response_model=RunSummary,
    responses=NOT_FOUND,
    summary="Continue a run that was paused, interrupted or restarted",
)
async def resume_run(run_id: UUID, state: StateDependency) -> RunSummary:
    run = await _require_run(state, run_id)

    try:
        # Validate up front so a client learns immediately that a terminal run
        # cannot be resumed, instead of via a background failure.
        if run.status in {WorkflowStatus.COMPLETED, WorkflowStatus.CANCELLED}:
            raise OrchestrationError(f"A {run.status.value} run cannot be resumed.")
    except OrchestrationError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "run_not_resumable", "message": str(error)},
        ) from error

    state.schedule(run_id, state.orchestrator.resume(run_id))

    return RunSummary.of(run)
