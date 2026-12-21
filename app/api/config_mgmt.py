"""Config tab APIs: Capabilities/Environments JSON editor and Sideload Manager."""

import asyncio
import json
from pathlib import Path
import shutil
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.workspace import resolve_workspace
from app.models.tenant import Workspace

router = APIRouter(tags=["config"])

_DEFAULT_CAPS = {
    "web_chrome": {"platform": "web", "browser": "chromium", "headless": True},
    "web_firefox": {"platform": "web", "browser": "firefox", "headless": True},
    "api_httpx": {"platform": "api"},
}


def _caps_file(workspace_id: str) -> Path:
    return get_settings().data_dir / "workspaces" / workspace_id / "capabilities.json"


def _sideload_dir(workspace_id: str) -> Path:
    return get_settings().data_dir / "workspaces" / workspace_id / "sideload"


class SideloadRename(BaseModel):
    new_name: str


@router.get("/capabilities")
async def get_capabilities(workspace: Workspace = Depends(resolve_workspace)) -> dict[str, Any]:
    """Return capabilities & environment configuration for the active workspace."""
    path = _caps_file(workspace.id)
    if not path.exists():
        return _DEFAULT_CAPS
    return json.loads(path.read_text(encoding="utf-8"))


@router.put("/capabilities")
async def save_capabilities(
    payload: dict[str, Any],
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, Any]:
    """Persist capabilities & environment configuration JSON."""
    path = _caps_file(workspace.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


@router.get("/sideload")
async def list_sideload_packages(
    workspace: Workspace = Depends(resolve_workspace),
) -> list[dict[str, Any]]:
    """List uploaded .apk/.apks/.xapk/.ipa packages in the active workspace."""
    sdir = _sideload_dir(workspace.id)
    if not sdir.exists():
        return []
    return [
        {"name": p.name, "size_bytes": p.stat().st_size}
        for p in sorted(sdir.iterdir())
        if p.is_file()
    ]


@router.post("/sideload", status_code=status.HTTP_201_CREATED)
async def upload_sideload_package(
    file: UploadFile = File(...),
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, Any]:
    """Upload a mobile build (.apk, .apks, .xapk, .ipa)."""
    allowed = {".apk", ".apks", ".xapk", ".ipa"}
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in allowed:
        raise HTTPException(status_code=400, detail="Allowed extensions: .apk, .apks, .xapk, .ipa")

    sdir = _sideload_dir(workspace.id)
    sdir.mkdir(parents=True, exist_ok=True)
    dest = sdir / name
    data = await file.read()
    dest.write_bytes(data)
    return {"name": name, "size_bytes": len(data)}


@router.patch("/sideload/{filename}")
async def rename_sideload_package(
    filename: str,
    payload: SideloadRename,
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, Any]:
    """Rename a sideload package safely inside the workspace sideload directory."""
    sdir = _sideload_dir(workspace.id)
    src = sdir / Path(filename).name
    if not src.exists():
        raise HTTPException(status_code=404, detail="Package not found")
    dst = sdir / Path(payload.new_name).name
    src.rename(dst)
    return {"name": dst.name, "size_bytes": dst.stat().st_size}


@router.delete("/sideload/{filename}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sideload_package(
    filename: str,
    workspace: Workspace = Depends(resolve_workspace),
) -> None:
    """Delete a sideload package."""
    src = _sideload_dir(workspace.id) / Path(filename).name
    if not src.exists():
        raise HTTPException(status_code=404, detail="Package not found")
    src.unlink()


@router.post("/sideload/{filename}/install")
async def install_sideload_package(
    filename: str,
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, str]:
    """Install an .apk package via adb if connected."""
    src = _sideload_dir(workspace.id) / Path(filename).name
    if not src.exists():
        raise HTTPException(status_code=404, detail="Package not found")
    if shutil.which("adb") is None:
        raise HTTPException(status_code=400, detail="adb is not installed on this server")
    proc = await asyncio.create_subprocess_exec(
        "adb", "install", "-r", str(src),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        raise HTTPException(status_code=500, detail=out.decode("utf-8", errors="replace"))
    return {"status": "installed", "package": src.name}
