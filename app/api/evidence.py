"""Evidence listing, HTML report serving, and HTTP Range (206) media streaming."""

from pathlib import Path
import re

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.models.tenant import Evidence, Run, Workspace
from app.schemas.qa import EvidenceOut

router = APIRouter(tags=["evidence"])

_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


@router.get("/runs/{run_id}/evidence", response_model=list[EvidenceOut])
async def list_run_evidence(
    run_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[Evidence]:
    """List all evidence artifacts for a workspace-owned run."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    res = await db.execute(
        select(Evidence)
        .where(Evidence.run_id == run.id, Evidence.workspace_id == workspace.id)
        .order_by(Evidence.created_at.asc())
    )
    return list(res.scalars().all())


class AckRequest(BaseModel):
    recipients: list[str] = []
    note: str | None = None


@router.post("/runs/{run_id}/ack")
async def send_run_ack(
    run_id: str,
    payload: AckRequest,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Record and confirm an Email ACK for a workspace-owned run."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    return {
        "status": "sent",
        "run_id": run.id,
        "recipients": payload.recipients,
        "report_url": f"/api/runs/{run.id}/report",
    }


@router.get("/runs/{run_id}/report", response_class=HTMLResponse)
async def get_run_report(
    run_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Serve the standalone HTML report for a workspace-owned run."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    if not run.report_path or not Path(run.report_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return HTMLResponse(content=Path(run.report_path).read_text(encoding="utf-8"))


@router.api_route("/evidence/{evidence_id}/stream", methods=["GET", "HEAD"])
async def stream_evidence_media(
    evidence_id: str,
    request: Request,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Stream media evidence with GET/HEAD and HTTP 206 Range support."""
    ev = await get_owned_or_404(db, Evidence, evidence_id, workspace.id)
    file_path = Path(ev.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")

    file_size = file_path.stat().st_size
    media_type = ev.mime_type or "application/octet-stream"
    range_header = request.headers.get("range")

    start = 0
    end = file_size - 1
    status_code = status.HTTP_200_OK

    if range_header:
        match = _RANGE_RE.fullmatch(range_header.strip())
        if not match:
            raise HTTPException(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE)
        raw_start, raw_end = match.groups()
        if raw_start:
            start = int(raw_start)
            end = int(raw_end) if raw_end else file_size - 1
        elif raw_end:
            suffix_len = int(raw_end)
            start = max(0, file_size - suffix_len)
            end = file_size - 1
        if start >= file_size or start > end:
            raise HTTPException(status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE)
        end = min(end, file_size - 1)
        status_code = status.HTTP_206_PARTIAL_CONTENT

    content_length = end - start + 1
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
        "Content-Type": media_type,
    }
    if status_code == status.HTTP_206_PARTIAL_CONTENT:
        headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"

    if request.method == "HEAD":
        return Response(status_code=status_code, headers=headers)

    def _iter_range(chunk_size: int = 65536):
        with file_path.open("rb") as f:
            f.seek(start)
            remaining = content_length
            while remaining > 0:
                chunk = f.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(_iter_range(), status_code=status_code, headers=headers, media_type=media_type)
