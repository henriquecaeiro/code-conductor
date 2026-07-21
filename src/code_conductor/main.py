from fastapi import FastAPI

from code_conductor.api.routes.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="CodeConductor",
        description=("Multi-agent orchestrator for software engineering workflows."),
        version="0.1.0",
    )

    app.include_router(health_router)

    return app


app = create_app()
