"""Healthcheck and workspace diagnostic endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.workspace import resolve_workspace
from app.models.tenant import Workspace

router = APIRouter(tags=["health"])


@router.get("/health")
async def healthcheck(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Verify API and database connectivity."""
    settings = get_settings()
    await db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "database": "ok",
    }


@router.get("/workspace")
async def current_workspace(
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, str]:
    """Return the active resolved workspace for the request."""
    return {
        "id": workspace.id,
        "slug": workspace.slug,
        "name": workspace.name,
    }
