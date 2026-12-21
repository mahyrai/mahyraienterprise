"""Dedicated Runner endpoints: trigger, list, detail, SSE stream, and human input."""

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import db as db_mod
from app.core.config import get_settings
from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.engine.runner import (
    execute_run,
    submit_human_input,
    subscribe_run_logs,
    unsubscribe_run_logs,
)
from app.models.tenant import Run, RunResult, Scenario, Workspace
from app.schemas.qa import RunOut, RunResultOut, RunTriggerRequest

router = APIRouter(prefix="/runs", tags=["runner"])


class HumanInputPayload(BaseModel):
    value: str | None = None


async def _load_run_out(db: AsyncSession, run: Run) -> RunOut:
    res = await db.execute(
        select(RunResult).where(RunResult.run_id == run.id, RunResult.workspace_id == run.workspace_id)
    )
    out = RunOut.model_validate(run)
    out.results = [RunResultOut.model_validate(r) for r in res.scalars().all()]
    return out


@router.post("", response_model=RunOut, status_code=status.HTTP_201_CREATED)
async def trigger_run(
    payload: RunTriggerRequest,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> RunOut:
    """Trigger execution of a Scenario or Suite from the dedicated Runner."""
    scenario = await get_owned_or_404(db, Scenario, payload.scenario_id, workspace.id)
    if scenario.status == "disabled":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot execute a disabled scenario",
        )

    run = Run(
        workspace_id=workspace.id,
        scenario_id=scenario.id,
        triggered_by=payload.triggered_by,
        env=payload.env,
        target_type=scenario.target_type,
        device_id=payload.device_id,
        vars_override_json=payload.vars_override or None,
        status="queued",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(execute_run(run.id, db_mod.AsyncSessionLocal))
    return await _load_run_out(db, run)


@router.get("", response_model=list[RunOut])
async def list_runs(
    tests: str | None = Query(default=None),
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[RunOut]:
    """List recent runs in the active workspace, optionally filtered by scenario code/id."""
    stmt = select(Run).where(Run.workspace_id == workspace.id)
    if tests:
        tokens = [t.strip() for t in tests.split(",") if t.strip()]
        if tokens:
            sc_res = await db.execute(
                select(Scenario.id).where(
                    Scenario.workspace_id == workspace.id,
                    (Scenario.id.in_(tokens)) | (Scenario.code.in_(tokens)),
                )
            )
            sc_ids = list(sc_res.scalars().all())
            if not sc_ids:
                return []
            stmt = stmt.where(Run.scenario_id.in_(sc_ids))
    res = await db.execute(stmt.order_by(Run.started_at.desc()).limit(50))
    return [await _load_run_out(db, r) for r in res.scalars().all()]


@router.get("/{run_id}", response_model=RunOut)
async def get_run(
    run_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> RunOut:
    """Get run detail and per-TC results (anti-IDOR protected)."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    return await _load_run_out(db, run)


@router.post("/{run_id}/input")
async def resume_paused_run(
    run_id: str,
    payload: HumanInputPayload,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Provide human input (OTP/CAPTCHA) to resume a paused run."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    if not submit_human_input(run.id, payload.value):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run is not currently waiting for human input",
        )
    return {"status": "resumed"}


@router.get("/{run_id}/log")
async def get_run_log(
    run_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[str]]:
    """Return persisted log lines for a workspace-owned run."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    log_file = get_settings().data_dir / "runs" / run.id / "run.log"
    if not log_file.exists():
        return {"lines": []}
    return {"lines": log_file.read_text(encoding="utf-8", errors="replace").splitlines()}


@router.get("/{run_id}/stream")
async def stream_run_logs(
    run_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream run logs via SSE, replaying prior lines on refresh/re-attach."""
    run = await get_owned_or_404(db, Run, run_id, workspace.id)
    log_file = get_settings().data_dir / "runs" / run.id / "run.log"

    async def _event_generator():
        sent_lines = 0
        if log_file.exists():
            lines = log_file.read_text(encoding="utf-8").splitlines()
            for line in lines:
                sent_lines += 1
                yield f"id: {sent_lines}\ndata: {line}\n\n"

        if run.status in {"pass", "fail", "error", "cancelled"}:
            yield f"event: done\ndata: {run.status}\n\n"
            return

        queue = subscribe_run_logs(run.id)
        try:
            while True:
                item = await asyncio.wait_for(queue.get(), timeout=30.0)
                if item is None:
                    yield "event: done\ndata: finished\n\n"
                    break
                sent_lines += 1
                yield f"id: {sent_lines}\ndata: {item}\n\n"
        except asyncio.TimeoutError:
            yield ": keepalive\n\n"
        finally:
            unsubscribe_run_logs(run.id, queue)

    return StreamingResponse(_event_generator(), media_type="text/event-stream")
