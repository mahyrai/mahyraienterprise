"""Phase 0 foundation tests: health, multi-tenancy, anti-IDOR, and orphan recovery."""

from fastapi import HTTPException
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import Base, create_engine_and_sessionmaker
from app.core.recovery import recover_orphaned_sessions
from app.core.workspace import ensure_default_workspace, get_owned_or_404
from app.main import app
from app.models.tenant import AISession, Device, Module, Run, Scenario, Workspace


@pytest.fixture
async def db_session() -> AsyncSession:
    """Provide an isolated in-memory SQLite async session per test."""
    engine, session_factory = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    await engine.dispose()


async def test_health_and_default_workspace(tmp_path, monkeypatch) -> None:
    """Healthcheck succeeds and default workspace resolves cleanly."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/test.db")
    from app.core.config import get_settings

    get_settings.cache_clear()

    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            health_resp = await client.get("/api/health")
            assert health_resp.status_code == 200
            assert health_resp.json()["status"] == "ok"
            assert health_resp.json()["database"] == "ok"

            ws_resp = await client.get("/api/workspace")
            assert ws_resp.status_code == 200
            assert ws_resp.json()["slug"] == "default"

            missing_ws = await client.get("/api/workspace", headers={"X-Workspace": "nonexistent"})
            assert missing_ws.status_code == 404


async def test_anti_idor_cross_workspace_blocked(db_session: AsyncSession) -> None:
    """Records owned by workspace A cannot be fetched by workspace B."""
    ws_a = Workspace(slug="squad-a", name="Squad A")
    ws_b = Workspace(slug="squad-b", name="Squad B")
    db_session.add_all([ws_a, ws_b])
    await db_session.commit()

    mod_a = Module(workspace_id=ws_a.id, name="Checkout", slug="checkout")
    db_session.add(mod_a)
    await db_session.commit()

    found = await get_owned_or_404(db_session, Module, mod_a.id, ws_a.id)
    assert found.id == mod_a.id

    with pytest.raises(HTTPException) as exc:
        await get_owned_or_404(db_session, Module, mod_a.id, ws_b.id)
    assert exc.value.status_code == 404


async def test_startup_orphan_recovery(db_session: AsyncSession) -> None:
    """Orphaned running runs, AI sessions, and device locks are recovered cleanly."""
    ws = await ensure_default_workspace(db_session)
    mod = Module(workspace_id=ws.id, name="Auth", slug="auth")
    db_session.add(mod)
    await db_session.flush()

    sc = Scenario(
        workspace_id=ws.id,
        module_id=mod.id,
        code="TC-001",
        title="Login flow",
        status="active",
    )
    db_session.add(sc)
    await db_session.flush()

    run = Run(workspace_id=ws.id, scenario_id=sc.id, status="running")
    db_session.add(run)
    await db_session.flush()

    device = Device(
        workspace_id=ws.id,
        name="Pixel 8",
        provider="adb",
        identifier="emulator-5554",
        status="busy",
        locked_by_run_id=run.id,
    )
    ai_session = AISession(
        workspace_id=ws.id,
        title="Debug login",
        status="running",
        active_turn_token="tok-123",
    )
    db_session.add_all([device, ai_session])
    await db_session.commit()

    summary = await recover_orphaned_sessions(db_session)
    assert summary == {
        "runs_recovered": 1,
        "devices_unlocked": 1,
        "ai_sessions_recovered": 1,
    }

    await db_session.refresh(run)
    await db_session.refresh(device)
    await db_session.refresh(ai_session)
    assert run.status == "error"
    assert run.failure_kind == "environment"
    assert device.status == "online"
    assert device.locked_by_run_id is None
    assert ai_session.status == "error"
    assert ai_session.active_turn_token is None
