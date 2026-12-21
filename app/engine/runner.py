"""Run orchestration, live SSE log broadcasting, and per-TC ever_passed tracking."""

import asyncio
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.engine.adapters.api_adapter import ApiAdapter
from app.engine.adapters.base import ExecutionContext, TargetAdapter
from app.engine.adapters.web_adapter import WebPlaywrightAdapter
from app.engine.exceptions import AssertionFailure, EnvironmentFailure, ExecutionFailure, SafetyGateBlocked
from app.engine.executor import execute_steps
from app.evidence.media import annotate_val_screenshot, compress_video_ffmpeg
from app.evidence.report import generate_html_report
from app.models.tenant import Device, Evidence, Run, RunResult, Scenario, TestStep, TestVar

_LOG_SUBSCRIBERS: dict[str, set[asyncio.Queue[str | None]]] = defaultdict(set)
_PAUSE_WAITERS: dict[str, tuple[asyncio.Event, dict[str, str | None]]] = {}


def subscribe_run_logs(run_id: str) -> asyncio.Queue[str | None]:
    """Subscribe to live log lines for an active run."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    _LOG_SUBSCRIBERS[run_id].add(queue)
    return queue


def unsubscribe_run_logs(run_id: str, queue: asyncio.Queue[str | None]) -> None:
    """Remove a subscriber queue when an SSE client disconnects."""
    _LOG_SUBSCRIBERS[run_id].discard(queue)
    if not _LOG_SUBSCRIBERS[run_id]:
        _LOG_SUBSCRIBERS.pop(run_id, None)


def submit_human_input(run_id: str, value: str | None) -> bool:
    """Deliver human input (e.g. OTP) to a paused run and wake its worker."""
    waiter = _PAUSE_WAITERS.get(run_id)
    if waiter is None:
        return False
    event, box = waiter
    box["value"] = value
    event.set()
    return True


def _build_default_adapter(target_type: str, browser_name: str = "chromium") -> TargetAdapter:
    if target_type == "api":
        return ApiAdapter()
    if target_type == "web":
        return WebPlaywrightAdapter(browser_name=browser_name)
    raise EnvironmentFailure(f"Target adapter '{target_type}' is not implemented in Phase 1")


async def _run_pytest_escape_hatch(target_ref: str, run_dir: Path, run_id: str) -> None:
    """Execute a pytest escape-hatch script and stream output to run.log."""
    import sys

    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "pytest",
        "-v",
        target_ref,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    assert proc.stdout is not None
    while True:
        raw = await proc.stdout.readline()
        if not raw:
            break
        await _append_log(run_dir, run_id, raw.decode("utf-8", errors="replace").rstrip())
    rc = await proc.wait()
    if rc != 0:
        raise AssertionFailure(f"pytest escape hatch failed with exit code {rc}")


async def _append_log(run_dir: Path, run_id: str, message: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    line = f"[{ts}] {message}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log_file = run_dir / "run.log"
    with log_file.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    for queue in list(_LOG_SUBSCRIBERS.get(run_id, ())):
        await queue.put(line)


async def _close_log_stream(run_id: str) -> None:
    for queue in list(_LOG_SUBSCRIBERS.get(run_id, ())):
        await queue.put(None)


async def _resolve_vars(
    db: AsyncSession,
    workspace_id: str,
    scenario_id: str,
    env: str,
    overrides: dict[str, Any] | None,
) -> dict[str, Any]:
    res = await db.execute(
        select(TestVar).where(
            TestVar.workspace_id == workspace_id,
            TestVar.env == env,
            (TestVar.scenario_id == scenario_id) | (TestVar.scenario_id.is_(None)),
        )
    )
    merged: dict[str, Any] = {}
    for var in res.scalars().all():
        merged[var.key] = var.value
    if overrides:
        merged.update(overrides)
    return merged


async def execute_run(
    run_id: str,
    session_factory: async_sessionmaker[AsyncSession],
    adapter_factory: Callable[[str], TargetAdapter] | None = None,
) -> None:
    """Execute a Run (single TC or Suite) and persist results, ever_passed, and evidence."""
    settings = get_settings()
    run_dir = settings.data_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    async with session_factory() as db:
        run = await db.get(Run, run_id)
        if run is None:
            return
        scenario = await db.get(Scenario, run.scenario_id)
        if scenario is None:
            run.status = "error"
            run.failure_kind = "environment"
            run.error_message = "Scenario not found"
            await db.commit()
            return

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        await db.commit()

        if scenario.type == "suite":
            child_res = await db.execute(
                select(Scenario)
                .where(
                    Scenario.workspace_id == run.workspace_id,
                    Scenario.suite_id == scenario.id,
                    Scenario.status != "disabled",
                )
                .order_by(Scenario.code.asc(), Scenario.created_at.asc())
            )
            tcs = list(child_res.scalars().all())
        else:
            tcs = [scenario]

        results_map: dict[str, RunResult] = {}
        tc_titles: dict[str, str] = {}
        for tc in tcs:
            tc_titles[tc.id] = f"{tc.code}: {tc.title}"
            rr = RunResult(
                workspace_id=run.workspace_id,
                run_id=run.id,
                scenario_id=tc.id,
                status="pending",
            )
            db.add(rr)
            results_map[tc.id] = rr
        await db.commit()

        overall_status = "pass"
        overall_failure_kind = "none"
        overall_error: str | None = None
        adapter: TargetAdapter | None = None

        try:
            browser_name = "chromium"
            if run.device_id:
                dev = await db.get(Device, run.device_id)
                if dev and dev.identifier.startswith("web:"):
                    browser_name = dev.identifier.split(":", 1)[1]
            adapter = adapter_factory(run.target_type) if adapter_factory else _build_default_adapter(run.target_type, browser_name)
            await _append_log(run_dir, run.id, f"[TC] Pre-flight OK for {scenario.code} ({run.target_type})")

            for tc in tcs:
                rr = results_map[tc.id]
                rr.status = "running"
                rr.started_at = datetime.now(timezone.utc)
                await db.commit()
                await _append_log(run_dir, run.id, f"[TC_STATUS] {tc.id} running")

                steps_res = await db.execute(
                    select(TestStep)
                    .where(TestStep.scenario_id == tc.id, TestStep.workspace_id == run.workspace_id)
                    .order_by(TestStep.step_order.asc())
                )
                steps = list(steps_res.scalars().all())
                vars_map = await _resolve_vars(
                    db, run.workspace_id, tc.id, run.env, run.vars_override_json
                )

                async def _log_cb(msg: str) -> None:
                    await _append_log(run_dir, run.id, msg)

                async def _pause_cb(prompt: str) -> str | None:
                    event = asyncio.Event()
                    box: dict[str, str | None] = {"value": None}
                    _PAUSE_WAITERS[run.id] = (event, box)
                    run.status = "paused_input"
                    await db.commit()
                    await _append_log(run_dir, run.id, f"[step] Paused for input: {prompt}")
                    try:
                        await asyncio.wait_for(event.wait(), timeout=300.0)
                    finally:
                        _PAUSE_WAITERS.pop(run.id, None)
                    run.status = "running"
                    await db.commit()
                    return box["value"]

                ctx = ExecutionContext(
                    run_id=run.id,
                    workspace_id=run.workspace_id,
                    env=run.env,
                    vars=vars_map,
                    evidence_dir=run_dir / "evidence",
                    allow_destructive=settings.safety_allow_destructive,
                    log_cb=_log_cb,
                    pause_cb=_pause_cb,
                )

                t0 = datetime.now(timezone.utc)
                try:
                    if tc.target_ref and tc.target_ref.endswith(".py"):
                        await _run_pytest_escape_hatch(tc.target_ref, run_dir, run.id)
                    else:
                        await execute_steps(steps, adapter, ctx, tc.code)
                    rr.status = "pass"
                    tc.ever_passed = True
                    tc.last_passed_at = datetime.now(timezone.utc)
                    await _append_log(run_dir, run.id, f"[TC_STATUS] {tc.id} pass")
                except SafetyGateBlocked as exc:
                    rr.status = "skip"
                    rr.error_message = str(exc)
                    await _append_log(run_dir, run.id, f"[TC_STATUS] {tc.id} skip")
                    await _append_log(run_dir, run.id, f"[TC] {tc.code} skipped: {exc}")
                except AssertionFailure as exc:
                    rr.status = "fail"
                    rr.failure_kind = "assertion"
                    rr.error_message = str(exc)
                    overall_status = "fail"
                    overall_failure_kind = "assertion"
                    overall_error = str(exc)
                    await _append_log(run_dir, run.id, f"[TC_STATUS] {tc.id} fail")
                    await _append_log(run_dir, run.id, f"[TC] {tc.code} failed (assertion): {exc}")
                except (EnvironmentFailure, ExecutionFailure, Exception) as exc:
                    rr.status = "error"
                    rr.failure_kind = "environment"
                    rr.error_message = str(exc)
                    overall_status = "error"
                    overall_failure_kind = "environment"
                    overall_error = str(exc)
                    await _append_log(run_dir, run.id, f"[TC_STATUS] {tc.id} error")
                    await _append_log(run_dir, run.id, f"[TC] {tc.code} error (environment): {exc}")
                finally:
                    t1 = datetime.now(timezone.utc)
                    rr.finished_at = t1
                    rr.duration_ms = int((t1 - t0).total_seconds() * 1000)

                    for art in ctx.artifacts:
                        art_path = Path(art["file_path"])
                        if art["kind"] == "val_screenshot":
                            annotate_val_screenshot(art_path, art.get("bbox"), art.get("label", "VAL"), tc_code=tc.code)
                        size = art_path.stat().st_size if art_path.exists() else None
                        db.add(
                            Evidence(
                                workspace_id=run.workspace_id,
                                run_id=run.id,
                                run_result_id=rr.id,
                                kind=art["kind"],
                                label=art.get("label"),
                                file_path=str(art_path),
                                mime_type=art.get("mime_type"),
                                size_bytes=size,
                            )
                        )
                    await db.commit()
        except Exception as exc:
            overall_status = "error"
            overall_failure_kind = "environment"
            overall_error = str(exc)
            await _append_log(run_dir, run.id, f"[TC] Environment failure: {exc}")
        finally:
            if adapter is not None:
                await adapter.close()

        raw_video_dir = run_dir / "evidence" / "raw_video"
        if raw_video_dir.exists():
            raw_files = sorted(raw_video_dir.glob("*.webm"))
            if raw_files:
                mp4_out = run_dir / "evidence" / "suite.mp4"
                compressed = await compress_video_ffmpeg(raw_files[0], mp4_out)
                if compressed is not None:
                    run.video_path = str(compressed)
                    db.add(
                        Evidence(
                            workspace_id=run.workspace_id,
                            run_id=run.id,
                            kind="video",
                            label="Execution Video",
                            file_path=str(compressed),
                            mime_type="video/mp4",
                            size_bytes=compressed.stat().st_size,
                        )
                    )
                    await db.commit()

        log_path = run_dir / "run.log"
        if log_path.exists():
            db.add(
                Evidence(
                    workspace_id=run.workspace_id,
                    run_id=run.id,
                    kind="log",
                    label="Execution Log",
                    file_path=str(log_path),
                    mime_type="text/plain",
                    size_bytes=log_path.stat().st_size,
                )
            )
            await db.commit()

        run.status = overall_status
        run.failure_kind = overall_failure_kind
        run.error_message = overall_error
        run.finished_at = datetime.now(timezone.utc)

        ev_res = await db.execute(select(Evidence).where(Evidence.run_id == run.id))
        ev_items = list(ev_res.scalars().all())
        report_path = run_dir / "report.html"
        generate_html_report(
            run=run,
            scenario=scenario,
            results=list(results_map.values()),
            evidence_items=ev_items,
            output_path=report_path,
            tc_titles=tc_titles,
        )
        run.report_path = str(report_path)
        db.add(
            Evidence(
                workspace_id=run.workspace_id,
                run_id=run.id,
                kind="report",
                label="HTML Report",
                file_path=str(report_path),
                mime_type="text/html",
                size_bytes=report_path.stat().st_size,
            )
        )
        await db.commit()
        await _close_log_stream(run.id)
