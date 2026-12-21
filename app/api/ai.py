"""Token-efficient AI Harness API: models, sessions, SSE messages, media, run-context, and Draft Gate."""

import hashlib
import json
from pathlib import Path
import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.models.tenant import AISession, Evidence, Module, Run, RunResult, Scenario, TestStep, Workspace

router = APIRouter(prefix="/ai", tags=["ai"])

_AVAILABLE_MODELS = [
    {
        "id": "fast-default",
        "name": "Fast Model",
        "description": "Low-latency, token-efficient model for drafting TCs and quick triage.",
        "default_effort": "low",
    },
    {
        "id": "balanced-pro",
        "name": "Balanced Pro",
        "description": "Higher accuracy for multi-TC suite design and complex failure analysis.",
        "default_effort": "low",
    },
    {
        "id": "deep-reasoner",
        "name": "Deep Reasoner",
        "description": "Extended reasoning for root-cause debugging across DOM/XML & logs.",
        "default_effort": "high",
    },
]

_ACTIVE_TURNS: dict[str, str] = {}


class AISessionCreate(BaseModel):
    title: str = "New Session"
    model: str = "fast-default"
    reasoning_effort: str = "low"


class AIMessageIn(BaseModel):
    content: str = Field(min_length=1)
    model: str | None = None
    reasoning_effort: str | None = None
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    run_id: str | None = None


class RunContextIn(BaseModel):
    run_id: str


@router.get("/models")
async def list_ai_models() -> list[dict[str, str]]:
    """Return available LLM models and default reasoning effort."""
    return _AVAILABLE_MODELS


@router.get("/sessions")
async def list_ai_sessions(
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List AI sessions in the active workspace."""
    res = await db.execute(
        select(AISession)
        .where(AISession.workspace_id == workspace.id)
        .order_by(AISession.updated_at.desc())
    )
    return [
        {
            "id": s.id,
            "title": s.title,
            "model": s.model,
            "reasoning_effort": s.reasoning_effort,
            "status": s.status,
            "ctx_hash": s.ctx_hash,
            "messages": s.messages_json,
            "updated_at": s.updated_at,
        }
        for s in res.scalars().all()
    ]


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_ai_session(
    payload: AISessionCreate,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a new workspace-scoped AI session."""
    session = AISession(
        workspace_id=workspace.id,
        title=payload.title,
        model=payload.model,
        reasoning_effort=payload.reasoning_effort,
        status="idle",
        messages_json=[],
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return {
        "id": session.id,
        "title": session.title,
        "model": session.model,
        "reasoning_effort": session.reasoning_effort,
        "status": session.status,
        "messages": session.messages_json,
    }


@router.get("/sessions/{session_id}")
async def get_ai_session(
    session_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get a single AI session (anti-IDOR protected)."""
    s = await get_owned_or_404(db, AISession, session_id, workspace.id)
    return {
        "id": s.id,
        "title": s.title,
        "model": s.model,
        "reasoning_effort": s.reasoning_effort,
        "status": s.status,
        "ctx_hash": s.ctx_hash,
        "messages": s.messages_json,
    }


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_ai_session(
    session_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an AI session."""
    s = await get_owned_or_404(db, AISession, session_id, workspace.id)
    _ACTIVE_TURNS.pop(s.id, None)
    await db.delete(s)
    await db.commit()


@router.post("/sessions/{session_id}/stop")
async def stop_ai_session(
    session_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Cancel an active AI turn cleanly."""
    s = await get_owned_or_404(db, AISession, session_id, workspace.id)
    _ACTIVE_TURNS.pop(s.id, None)
    s.status = "cancelled"
    s.active_turn_token = None
    await db.commit()
    return {"status": "cancelled"}


@router.post("/media")
async def upload_ai_media(
    file: UploadFile = File(...),
    workspace: Workspace = Depends(resolve_workspace),
) -> dict[str, Any]:
    """Upload PNG/JPG/WebP/PDF attachment for AI chat."""
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix}")

    media_dir = get_settings().data_dir / "ai_media" / workspace.id
    media_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:12]}_{Path(file.filename or 'upload').name}"
    dest = media_dir / safe_name
    content = await file.read()
    dest.write_bytes(content)
    return {
        "filename": file.filename,
        "stored_name": safe_name,
        "size_bytes": len(content),
        "mime_type": file.content_type,
    }


@router.post("/run-context")
async def extract_run_context(
    payload: RunContextIn,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Extract compact failed-run summary, results, and diagnostics for 1-click AI debugging."""
    run = await get_owned_or_404(db, Run, payload.run_id, workspace.id)
    sc = await get_owned_or_404(db, Scenario, run.scenario_id, workspace.id)
    res_rows = (
        await db.execute(select(RunResult).where(RunResult.run_id == run.id))
    ).scalars().all()
    ev_rows = (
        await db.execute(select(Evidence).where(Evidence.run_id == run.id))
    ).scalars().all()

    log_snippet = ""
    for ev in ev_rows:
        if ev.kind == "log" and Path(ev.file_path).exists():
            lines = Path(ev.file_path).read_text(encoding="utf-8", errors="replace").splitlines()
            log_snippet = "\n".join(lines[-25:])
            break

    return {
        "run_id": run.id,
        "scenario_code": sc.code,
        "scenario_title": sc.title,
        "status": run.status,
        "failure_kind": run.failure_kind,
        "error_message": run.error_message,
        "failed_results": [
            {"scenario_id": r.scenario_id, "status": r.status, "error": r.error_message}
            for r in res_rows
            if r.status in {"fail", "error"}
        ],
        "log_tail": log_snippet,
    }


@router.post("/sessions/{session_id}/messages")
async def send_ai_message(
    session_id: str,
    payload: AIMessageIn,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Process a user prompt via SSE with anti-clobber token, ctx_hash, and Draft Gate."""
    session = await get_owned_or_404(db, AISession, session_id, workspace.id)
    turn_token = uuid.uuid4().hex
    _ACTIVE_TURNS[session.id] = turn_token

    if payload.model:
        session.model = payload.model
    if payload.reasoning_effort:
        session.reasoning_effort = payload.reasoning_effort
    if session.title == "New Session":
        session.title = payload.content.strip()[:48] or "New Session"

    messages = list(session.messages_json or [])
    messages.append({"role": "user", "content": payload.content, "attachments": payload.attachments})
    session.status = "running"
    session.active_turn_token = turn_token
    session.ctx_hash = hashlib.sha256(
        json.dumps({"m": len(messages), "model": session.model, "effort": session.reasoning_effort}).encode()
    ).hexdigest()[:16]
    session.messages_json = messages
    await db.commit()

    async def _sse():
        def _sse_evt(event: str, data: Any) -> str:
            return f"event: {event}\ndata: {json.dumps(data)}\n\n"

        yield _sse_evt("thinking", {"summary": f"Analyzing request with {session.model} ({session.reasoning_effort} effort)..."})

        draft_created = None
        lower = payload.content.lower()

        if payload.run_id:
            ctx_data = await extract_run_context(RunContextIn(run_id=payload.run_id), workspace, db)
            yield _sse_evt("tool", {"name": "Inspect Run Context", "hint": ctx_data["scenario_code"], "status": "ok", "output": ctx_data["log_tail"] or ctx_data["error_message"] or "Run inspected"})
            reply = (
                f"**Root-Cause Summary for `{ctx_data['scenario_code']}`** (`{ctx_data['status']}` / `{ctx_data['failure_kind']}`):\n"
                f"- Error: `{ctx_data['error_message'] or 'See failed step logs'}`\n"
                f"- Next step: Check target URL/selector readiness or update variable overrides in Runner."
            )
        elif any(k in lower for k in ("draft", "create", "buat", "test case", "suite")):
            mod = (
                await db.execute(select(Module).where(Module.workspace_id == workspace.id).limit(1))
            ).scalar_one_or_none()
            if mod is None:
                mod = Module(workspace_id=workspace.id, name="General", slug="general")
                db.add(mod)
                await db.flush()

            target_type = "api" if "api" in lower else "web"
            code = f"AI-{uuid.uuid4().hex[:4].upper()}"
            title = re.sub(r"\s+", " ", payload.content.strip())[:60]
            draft_sc = Scenario(
                workspace_id=workspace.id,
                module_id=mod.id,
                code=code,
                title=title,
                type="tc",
                status="draft",
                priority="medium",
                target_type=target_type,
                expected_result="Verify expected behavior passes with zero errors.",
            )
            db.add(draft_sc)
            await db.flush()
            if target_type == "api":
                db.add_all([
                    TestStep(workspace_id=workspace.id, scenario_id=draft_sc.id, step_order=1, keyword="api_request", target="http://127.0.0.1:8000/api/health"),
                    TestStep(workspace_id=workspace.id, scenario_id=draft_sc.id, step_order=2, keyword="assert_status", value="200", is_validation=True),
                ])
            else:
                db.add_all([
                    TestStep(workspace_id=workspace.id, scenario_id=draft_sc.id, step_order=1, keyword="open_url", target="https://example.com"),
                    TestStep(workspace_id=workspace.id, scenario_id=draft_sc.id, step_order=2, keyword="assert_visible", target="body", is_validation=True),
                ])
            await db.commit()
            draft_created = {"id": draft_sc.id, "code": draft_sc.code, "title": draft_sc.title, "status": "draft"}
            yield _sse_evt("tool", {"name": "Draft Review Gate", "hint": f"Saved {code} as draft", "status": "ok", "output": json.dumps(draft_created)})
            reply = (
                f"**Draft Review (Stage 1)** — Saved `{code}` (`{draft_sc.title}`) with status `draft` in `{mod.name}`.\n\n"
                f"Review the steps in the Scenarios table and click **✓ Approve** when ready to execute in Runner."
            )
        else:
            reply = (
                f"Ready (`{session.model}`, effort=`{session.reasoning_effort}`). "
                f"Ask me to **draft a Web/API test case** (saved as `draft` for your review) or attach a failed run to diagnose."
            )

        # Anti-clobber guard: only persist if this turn is still active
        if _ACTIVE_TURNS.get(session.id) == turn_token:
            await db.refresh(session)
            if session.active_turn_token == turn_token:
                updated_msgs = list(session.messages_json or [])
                updated_msgs.append({"role": "assistant", "content": reply, "draft": draft_created})
                session.messages_json = updated_msgs
                session.status = "idle"
                session.active_turn_token = None
                await db.commit()
            _ACTIVE_TURNS.pop(session.id, None)

        yield _sse_evt("message", {"content": reply, "draft": draft_created})
        yield _sse_evt("done", {"status": "idle", "title": session.title})

    return StreamingResponse(_sse(), media_type="text/event-stream")
