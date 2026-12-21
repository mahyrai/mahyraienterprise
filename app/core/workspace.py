"""Workspace resolution choke point and strict anti-IDOR helpers."""

from typing import TypeVar

from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.models.tenant import Workspace

ModelT = TypeVar("ModelT")


async def ensure_default_workspace(db: AsyncSession) -> Workspace:
    """Return the seeded default workspace, creating it if absent."""
    settings = get_settings()
    result = await db.execute(
        select(Workspace).where(Workspace.slug == settings.default_workspace_slug)
    )
    workspace = result.scalar_one_or_none()
    if workspace is not None:
        return workspace

    workspace = Workspace(
        slug=settings.default_workspace_slug,
        name=settings.default_workspace_name,
    )
    db.add(workspace)
    await db.commit()
    await db.refresh(workspace)
    return workspace


async def resolve_workspace(
    x_workspace: str | None = Header(default=None, alias="X-Workspace"),
    ws: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> Workspace:
    """Single choke point resolving the active tenant workspace for every request."""
    settings = get_settings()
    explicit = x_workspace if x_workspace is not None else ws
    slug = (explicit or settings.default_workspace_slug).strip()
    if not slug:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace header cannot be empty",
        )

    result = await db.execute(select(Workspace).where(Workspace.slug == slug))
    workspace = result.scalar_one_or_none()
    if workspace is None:
        if explicit is None:
            return await ensure_default_workspace(db)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    return workspace


async def get_owned_or_404(
    db: AsyncSession,
    model: type[ModelT],
    record_id: str,
    workspace_id: str,
) -> ModelT:
    """Fetch a tenant-owned record by ID, enforcing workspace ownership (anti-IDOR)."""
    result = await db.execute(
        select(model).where(
            model.id == record_id,  # type: ignore[attr-defined]
            model.workspace_id == workspace_id,  # type: ignore[attr-defined]
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resource not found",
        )
    return record
