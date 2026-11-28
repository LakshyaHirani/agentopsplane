from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from agentopsplane.config import Settings
from agentopsplane.db import initialize_database
from agentopsplane.routers import context, governance, operations, runs, workflows


def create_app(
    settings: Settings | None = None,
    database_path: str | None = None,
) -> FastAPI:
    actual_settings = settings or Settings.from_env()
    db_path = database_path or actual_settings.database_path

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize_database(db_path)
        yield

    app = FastAPI(
        title="AgentOpsPlane API",
        version="0.1.0",
        summary="Reliability, observability and governance infrastructure for AI agents.",
        description=(
            "A framework-neutral control plane for agent runs, tool authorization, "
            "approvals, durable workflow ledgers, context and evaluation."
        ),
        lifespan=lifespan,
    )
    app.state.settings = actual_settings
    app.state.database_path = db_path

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "agentopsplane"}

    app.include_router(runs.router)
    app.include_router(governance.router)
    app.include_router(context.router)
    app.include_router(workflows.router)
    app.include_router(operations.router)
    return app


app = create_app()
