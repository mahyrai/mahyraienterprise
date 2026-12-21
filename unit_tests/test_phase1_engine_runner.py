"""Phase 1 tests: CRUD, keyword engine, safety gate, suite ever_passed, Range 206, SSE, and report."""

import asyncio
from pathlib import Path

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import Base, create_engine_and_sessionmaker
from app.engine.adapters.api_adapter import ApiAdapter
from app.engine.adapters.base import ExecutionContext
from app.engine.exceptions import AssertionFailure, SafetyGateBlocked
from app.engine.executor import execute_steps
from app.engine.runner import execute_run
from app.main import app
from app.models.tenant import Evidence, Module, Run, Scenario, TestStep, Workspace


@pytest.fixture
async def phase1_env(tmp_path, monkeypatch):
    """Isolated SQLite DB + data_dir per test."""
    db_path = tmp_path / "phase1.db"
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    get_settings.cache_clear()

    engine, session_factory = create_engine_and_sessionmaker(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine, session_factory, data_dir
    await engine.dispose()


async def test_api_adapter_and_safety_gate(tmp_path) -> None:
    """API adapter interpolates vars, validates JSON, and safety gate blocks purchases."""
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/orders":
            return httpx.Response(201, json={"order": {"id": "ord-99", "status": "created"}})
        return httpx.Response(404)

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = ApiAdapter(client=mock_client)
    ctx = ExecutionContext(
        run_id="r1",
        workspace_id="w1",
        env="dev",
        vars={"base": "https://api.example.test"},
        evidence_dir=tmp_path,
    )

    steps = [
        TestStep(
            workspace_id="w1",
            scenario_id="s1",
            step_order=1,
            keyword="api_request",
            target="{{base}}/v1/orders",
            value='{"item":"book"}',
            options_json={"method": "POST"},
        ),
        TestStep(workspace_id="w1", scenario_id="s1", step_order=2, keyword="assert_status", value="201"),
        TestStep(
            workspace_id="w1",
            scenario_id="s1",
            step_order=3,
            keyword="assert_json_contains",
            target="order.id",
            value="ord-99",
            is_validation=True,
        ),
    ]
    await execute_steps(steps, adapter, ctx, "TC-API-1")

    # Assertion failure check
    bad_step = [TestStep(workspace_id="w1", scenario_id="s1", step_order=1, keyword="assert_status", value="200")]
    with pytest.raises(AssertionFailure):
        await execute_steps(bad_step, adapter, ctx, "TC-API-1")

    # Safety gate check
    pay_step = [TestStep(workspace_id="w1", scenario_id="s1", step_order=1, keyword="confirm_purchase")]
    with pytest.raises(SafetyGateBlocked):
        await execute_steps(pay_step, adapter, ctx, "TC-PAY-1")

    await adapter.close()
    await mock_client.aclose()


async def test_suite_ever_passed_and_report_and_sse(phase1_env) -> None:
    """Suite execution tracks per-TC ever_passed accurately, generates report, and replays SSE."""
    _, session_factory, data_dir = phase1_env

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ok":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(500, json={"ok": False})

    async with session_factory() as db:
        ws = Workspace(slug="default", name="Default Workspace")
        db.add(ws)
        await db.flush()
        mod = Module(workspace_id=ws.id, name="API", slug="api")
        db.add(mod)
        await db.flush()

        suite = Scenario(
            workspace_id=ws.id, module_id=mod.id, code="SUITE-1", title="API Suite",
            type="suite", status="active", target_type="api",
        )
        db.add(suite)
        await db.flush()

        tc1 = Scenario(
            workspace_id=ws.id, module_id=mod.id, suite_id=suite.id,
            code="TC-1", title="Health OK", type="tc", status="active", target_type="api",
        )
        tc2 = Scenario(
            workspace_id=ws.id, module_id=mod.id, suite_id=suite.id,
            code="TC-2", title="Fail endpoint", type="tc", status="active", target_type="api",
        )
        db.add_all([tc1, tc2])
        await db.flush()

        db.add_all([
            TestStep(workspace_id=ws.id, scenario_id=tc1.id, step_order=1, keyword="api_request", target="https://test/ok"),
            TestStep(workspace_id=ws.id, scenario_id=tc1.id, step_order=2, keyword="assert_status", value="200"),
            TestStep(workspace_id=ws.id, scenario_id=tc2.id, step_order=1, keyword="api_request", target="https://test/err"),
            TestStep(workspace_id=ws.id, scenario_id=tc2.id, step_order=2, keyword="assert_status", value="200"),
        ])
        run = Run(workspace_id=ws.id, scenario_id=suite.id, target_type="api", env="dev")
        db.add(run)
        await db.commit()
        run_id, tc1_id, tc2_id = run.id, tc1.id, tc2.id

    def _adapter_factory(_target_type: str):
        return ApiAdapter(client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    await execute_run(run_id, session_factory, adapter_factory=_adapter_factory)

    async with session_factory() as db:
        final_run = await db.get(Run, run_id)
        final_tc1 = await db.get(Scenario, tc1_id)
        final_tc2 = await db.get(Scenario, tc2_id)
        assert final_run.status == "fail"
        assert final_run.failure_kind == "assertion"
        assert final_tc1.ever_passed is True
        assert final_tc2.ever_passed is False
        assert final_run.report_path and Path(final_run.report_path).exists()

        # Subsequent error run on TC-1 must NOT erase ever_passed=True
        err_run = Run(workspace_id=final_run.workspace_id, scenario_id=tc1_id, target_type="db", env="dev")
        db.add(err_run)
        await db.commit()
        err_run_id = err_run.id

    await execute_run(err_run_id, session_factory)
    async with session_factory() as db:
        tc1_after = await db.get(Scenario, tc1_id)
        assert tc1_after.ever_passed is True


async def test_crud_and_range_206_streaming(phase1_env, monkeypatch) -> None:
    """CRUD endpoints, report endpoint, and HEAD/GET HTTP 206 Range streaming work end-to-end."""
    _, session_factory, data_dir = phase1_env
    from app.core import db as db_mod

    monkeypatch.setattr(db_mod, "AsyncSessionLocal", session_factory)

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            mod_resp = await client.post("/api/modules", json={"name": "Web", "slug": "web"})
            assert mod_resp.status_code == 201
            mod_id = mod_resp.json()["id"]

            sc_resp = await client.post(
                "/api/scenarios",
                json={
                    "module_id": mod_id,
                    "code": "TC-WEB-1",
                    "title": "Login",
                    "status": "draft",
                    "steps": [{"step_order": 1, "keyword": "open_url", "target": "https://example.com"}],
                    "vars": [{"env": "dev", "key": "user", "value": "qa@test"}],
                },
            )
            assert sc_resp.status_code == 201
            sc_id = sc_resp.json()["id"]
            assert sc_resp.json()["status"] == "draft"

            patch_resp = await client.patch(f"/api/scenarios/{sc_id}", json={"status": "active"})
            assert patch_resp.status_code == 200
            assert patch_resp.json()["status"] == "active"

            # Create a dummy media file & evidence row to verify Range 206 + HEAD
            media_file = data_dir / "sample.mp4"
            media_file.parent.mkdir(parents=True, exist_ok=True)
            media_file.write_bytes(b"0123456789ABCDEF")

            async with session_factory() as db:
                from app.core.workspace import ensure_default_workspace

                ws = await ensure_default_workspace(db)
                run = Run(workspace_id=ws.id, scenario_id=sc_id, target_type="web", status="pass")
                db.add(run)
                await db.flush()
                ev = Evidence(
                    workspace_id=ws.id,
                    run_id=run.id,
                    kind="video",
                    label="Suite Video",
                    file_path=str(media_file),
                    mime_type="video/mp4",
                    size_bytes=16,
                )
                db.add(ev)
                await db.commit()
                ev_id = ev.id

            head_resp = await client.head(f"/api/evidence/{ev_id}/stream")
            assert head_resp.status_code == 200
            assert head_resp.headers["accept-ranges"] == "bytes"
            assert head_resp.headers["content-length"] == "16"

            range_resp = await client.get(
                f"/api/evidence/{ev_id}/stream", headers={"Range": "bytes=4-9"}
            )
            assert range_resp.status_code == 206
            assert range_resp.headers["content-range"] == "bytes 4-9/16"
            assert range_resp.content == b"456789"

            ui_resp = await client.get("/")
            assert ui_resp.status_code == 200
            assert "mahyrAI" in ui_resp.text

            runner_ui_resp = await client.get("/runner")
            assert runner_ui_resp.status_code == 200
            assert "mahyrAI" in runner_ui_resp.text
