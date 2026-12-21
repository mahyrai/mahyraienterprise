"""Workspace-scoped Module CRUD endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.models.tenant import Module, Workspace
from app.schemas.qa import ModuleCreate, ModuleOut

router = APIRouter(prefix="/modules", tags=["modules"])


@router.get("", response_model=list[ModuleOut])
async def list_modules(
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[Module]:
    """List all product/module tabs in the active workspace."""
    result = await db.execute(
        select(Module)
        .where(Module.workspace_id == workspace.id)
        .order_by(Module.sort_order.asc(), Module.created_at.asc())
    )
    return list(result.scalars().all())


@router.post("", response_model=ModuleOut, status_code=status.HTTP_201_CREATED)
async def create_module(
    payload: ModuleCreate,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> Module:
    """Create a new product/module tab in the active workspace."""
    module = Module(
        workspace_id=workspace.id,
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        sort_order=payload.sort_order,
    )
    db.add(module)
    await db.commit()
    await db.refresh(module)
    return module


@router.delete("/{module_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_module(
    module_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a workspace-owned module."""
    module = await get_owned_or_404(db, Module, module_id, workspace.id)
    await db.delete(module)
    await db.commit()
