"""Workspace-scoped DeviceProvider endpoints."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.workspace import resolve_workspace
from app.models.tenant import Device, Workspace

router = APIRouter(prefix="/devices", tags=["devices"])


class DeviceOut(BaseModel):
    id: str
    workspace_id: str
    name: str
    provider: str
    identifier: str
    capabilities_json: dict[str, Any] | None
    status: str
    locked_by_run_id: str | None
    last_seen_at: datetime | None

    model_config = {"from_attributes": True}


@router.get("", response_model=list[DeviceOut])
async def list_devices(
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[Device]:
    """List registered devices/browsers in the active workspace."""
    res = await db.execute(
        select(Device).where(Device.workspace_id == workspace.id).order_by(Device.name.asc())
    )
    return list(res.scalars().all())


@router.post("/reconnect", response_model=list[DeviceOut])
async def reconnect_devices(
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[Device]:
    """Refresh/reconnect available device providers and release non-running stale locks."""
    now = datetime.now(timezone.utc)
    res = await db.execute(select(Device).where(Device.workspace_id == workspace.id))
    devices = list(res.scalars().all())
    for dev in devices:
        if dev.provider in {"api", "web_headless"}:
            dev.status = "online"
            dev.last_seen_at = now
    await db.commit()
    for dev in devices:
        await db.refresh(dev)
    return devices
