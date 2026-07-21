from fastapi import FastAPI


def create_app() -> FastAPI:
    return FastAPI(
        title="CodeConductor",
        description=("Multi-agent orchestrator for software engineering workflows."),
        version="0.1.0",
    )


app = create_app()
