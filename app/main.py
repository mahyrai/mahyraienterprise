"""FastAPI application entrypoint with startup seeding and orphan recovery."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.ai import router as ai_router
from app.api.config_mgmt import router as config_router
from app.api.devices import router as devices_router
from app.api.evidence import router as evidence_router
from app.api.health import router as health_router
from app.api.modules import router as modules_router
from app.api.runner import router as runner_router
from app.api.scenarios import router as scenarios_router
from app.core import db as db_mod
from app.core.config import get_settings
from app.core.recovery import recover_orphaned_sessions
from app.core.seed import seed_default_workspace_data
from app.core.workspace import ensure_default_workspace
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize tables, seed default workspace, and recover orphaned sessions."""
    async with db_mod.engine.begin() as conn:
        await conn.run_sync(db_mod.Base.metadata.create_all)

    async with db_mod.AsyncSessionLocal() as db:
        default_ws = await ensure_default_workspace(db)
        await seed_default_workspace_data(db, default_ws)
        recovery_summary = await recover_orphaned_sessions(db)
        app.state.startup_recovery = recovery_summary

    yield
    await db_mod.engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    for router in (
        health_router,
        modules_router,
        scenarios_router,
        runner_router,
        evidence_router,
        devices_router,
        ai_router,
        config_router,
    ):
        application.include_router(router, prefix="/api")

    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    if frontend_dir.exists():
        application.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

        @application.get("/", include_in_schema=False)
        async def serve_index() -> FileResponse:
            return FileResponse(frontend_dir / "index.html")

        @application.get("/runner", include_in_schema=False)
        async def serve_runner() -> FileResponse:
            return FileResponse(frontend_dir / "runner.html")

    return application


app = create_app()
