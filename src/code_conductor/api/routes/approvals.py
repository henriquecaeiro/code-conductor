"""Approval endpoints.

A gate is decided exactly once. Approving and rejecting are separate calls so a
client cannot flip a decision by resending a payload with a different field.
"""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from code_conductor.api.dependencies import StateDependency
from code_conductor.api.schemas import (
    ApprovalDecisionRequest,
    ApprovalView,
    ErrorResponse,
    RunSummary,
)
from code_conductor.domain.enums import ApprovalDecision
from code_conductor.persistence.repositories import (
    ApprovalAlreadyDecidedError,
    ApprovalNotFoundError,
)

router = APIRouter(prefix="/api/v1/approvals", tags=["approvals"])

RESPONSES: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorResponse, "description": "The approval does not exist."},
    409: {"model": ErrorResponse, "description": "The approval was already decided."},
}


async def _decide(
    approval_id: UUID,
    decision: ApprovalDecision,
    payload: ApprovalDecisionRequest,
    state: StateDependency,
) -> RunSummary:
    try:
        run = await state.orchestrator.decide_approval(
            approval_id,
            decision=decision,
            decided_by=payload.decided_by,
            comment=payload.comment,
        )
    except ApprovalNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "approval_not_found", "message": str(error)},
        ) from error
    except ApprovalAlreadyDecidedError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "approval_already_decided", "message": str(error)},
        ) from error

    if decision is ApprovalDecision.APPROVED:
        # An approval is what unblocks the run, so continue it in the
        # background rather than making the client poll.
        state.schedule(
            run.workflow_id,
            state.orchestrator.drive(run.workflow_id),
        )

    return RunSummary.of(run)


@router.get(
    "/{approval_id}",
    response_model=ApprovalView,
    responses=RESPONSES,
    summary="Read a gate and its decision",
)
async def get_approval(approval_id: UUID, state: StateDependency) -> ApprovalView:
    async with state.database.unit_of_work() as uow:
        workflow_id = await uow.repositories.approvals.workflow_of(approval_id)

        if workflow_id is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "code": "approval_not_found",
                    "message": f"Approval {approval_id} was not found.",
                },
            )

        rows = await uow.repositories.approvals.list_detailed(workflow_id)

    for row in rows:
        if row.approval_id == str(approval_id):
            return ApprovalView.of(row)

    raise HTTPException(  # pragma: no cover - unreachable while the row exists
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "approval_not_found", "message": "The gate disappeared."},
    )


@router.post(
    "/{approval_id}/approve",
    response_model=RunSummary,
    responses=RESPONSES,
    summary="Approve a gate and continue the run",
)
async def approve(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    state: StateDependency,
) -> RunSummary:
    return await _decide(approval_id, ApprovalDecision.APPROVED, payload, state)


@router.post(
    "/{approval_id}/reject",
    response_model=RunSummary,
    responses=RESPONSES,
    summary="Reject a gate and leave the run stopped",
)
async def reject(
    approval_id: UUID,
    payload: ApprovalDecisionRequest,
    state: StateDependency,
) -> RunSummary:
    return await _decide(approval_id, ApprovalDecision.REJECTED, payload, state)
