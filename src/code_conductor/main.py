from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from code_conductor.api.dependencies import AppState, build_state
from code_conductor.api.routes.approvals import router as approvals_router
from code_conductor.api.routes.health import router as health_router
from code_conductor.api.routes.runs import router as runs_router
from code_conductor.api.routes.runtime import router as runtime_router

DESCRIPTION = """\
Multi-agent orchestrator for software engineering workflows.

A run turns an informal request into a specification, an investigation, an
implementation in an isolated Git worktree and an independent review. Every
sensitive step stops for a human: commit and push are separate authorizations,
and silence is never treated as approval.

Agents run on locally installed, already-authenticated CLIs. No paid API key is
required.
"""


def _problem(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Own the database and orchestrator for the life of the process."""
    state: AppState = getattr(app.state, "code_conductor", None) or build_state()

    # Creating the schema keeps a fresh checkout usable without running Alembic
    # first; migrations remain the mechanism for evolving an existing database.
    await state.database.create_schema()
    app.state.code_conductor = state

    try:
        yield
    finally:
        await state.close()


def create_app(state: AppState | None = None) -> FastAPI:
    app = FastAPI(
        title="CodeConductor",
        description=DESCRIPTION,
        version="0.1.0",
        lifespan=lifespan,
    )

    if state is not None:
        app.state.code_conductor = state

    app.include_router(health_router)
    app.include_router(runs_router)
    app.include_router(runtime_router)
    app.include_router(approvals_router)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        """Return one error shape, whether the detail was structured or not."""
        detail = exc.detail

        if isinstance(detail, dict) and "code" in detail:
            body = {
                "code": detail["code"],
                "message": detail.get("message", ""),
                "details": detail.get("details", {}),
            }
        else:
            body = _problem("http_error", str(detail))

        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_problem(
                "validation_error",
                "The request payload is invalid.",
                errors=exc.errors(),
            ),
        )

    return app


app = create_app()
