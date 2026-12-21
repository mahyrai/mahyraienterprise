"""FastAPI application entrypoint with startup seeding and orphan recovery."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.api.evidence import router as evidence_router
from app.api.health import router as health_router
from app.api.modules import router as modules_router
from app.api.runner import router as runner_router
from app.api.scenarios import router as scenarios_router
from app.core.config import get_settings
from app.core.db import AsyncSessionLocal, Base, engine
from app.core.recovery import recover_orphaned_sessions
from app.core.workspace import ensure_default_workspace
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize tables, seed default workspace, and recover orphaned sessions."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        await ensure_default_workspace(db)
        recovery_summary = await recover_orphaned_sessions(db)
        app.state.startup_recovery = recovery_summary

    yield
    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )
    application.include_router(health_router)
    application.include_router(modules_router)
    application.include_router(scenarios_router)
    application.include_router(runner_router)
    application.include_router(evidence_router)
    return application


app = create_app()
