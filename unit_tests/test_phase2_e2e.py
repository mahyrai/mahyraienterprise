"""End-to-end tests for seeded suites, devices, AI Harness, Draft Gate, Capabilities, and Sideload."""

from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import get_settings
from app.core.db import Base, create_engine_and_sessionmaker
from app.main import app


@pytest.fixture
async def e2e_env(tmp_path, monkeypatch):
    db_path = tmp_path / "e2e.db"
    data_dir = tmp_path / "data"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path}")
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    get_settings.cache_clear()

    engine, session_factory = create_engine_and_sessionmaker(f"sqlite+aiosqlite:///{db_path}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    from app.core import db as db_mod

    monkeypatch.setattr(db_mod, "AsyncSessionLocal", session_factory)
    yield session_factory
    await engine.dispose()


async def test_seeded_suites_devices_and_autosave(e2e_env) -> None:
    """Startup seeds Web + API suites & devices, and PUT /api/scenarios/{code} autosaves."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            mods = (await client.get("/api/scenarios/modules")).json()
            assert len(mods) >= 2

            scenarios = (await client.get("/api/scenarios")).json()
            codes = {s["code"] for s in scenarios}
            assert "WEB-SUITE-01" in codes
            assert "API-SUITE-01" in codes

            devs = (await client.get("/api/devices")).json()
            assert len(devs) >= 3
            rec = await client.post("/api/devices/reconnect")
            assert rec.status_code == 200

            # Autosave by code
            upd = await client.put(
                "/api/scenarios/API-HLT-001",
                json={"vars": [{"env": "dev", "key": "base_url", "value": "http://127.0.0.1:9000", "field_type": "text"}]},
            )
            assert upd.status_code == 200
            assert upd.json()["vars"][0]["value"] == "http://127.0.0.1:9000"


async def test_ai_models_sessions_draft_gate_and_config(e2e_env) -> None:
    """AI models, sessions, SSE draft creation, stop, capabilities, and sideload work end-to-end."""
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            models = (await client.get("/api/ai/models")).json()
            assert any(m["id"] == "fast-default" for m in models)

            sess = (
                await client.post(
                    "/api/ai/sessions",
                    json={"model": "fast-default", "reasoning_effort": "high"},
                )
            ).json()
            assert sess["reasoning_effort"] == "high"

            msg_resp = await client.post(
                f"/api/ai/sessions/{sess['id']}/messages",
                json={"content": "Draft an API test case for health endpoint", "model": "balanced-pro", "reasoning_effort": "high"},
            )
            assert msg_resp.status_code == 200
            assert "Draft Review (Stage 1)" in msg_resp.text

            # Confirm draft scenario exists in DB
            drafts = (await client.get("/api/scenarios?status=draft")).json()
            assert any(d["code"].startswith("AI-") for d in drafts)

            # Capabilities & Sideload
            caps_put = await client.put("/api/capabilities", json={"web_chrome": {"headless": False}})
            assert caps_put.status_code == 200
            assert (await client.get("/api/capabilities")).json()["web_chrome"]["headless"] is False

            up = await client.post(
                "/api/sideload",
                files={"file": ("demo-app.apk", b"PK\x03\x04dummy", "application/vnd.android.package-archive")},
            )
            assert up.status_code == 201
            assert len((await client.get("/api/sideload")).json()) == 1

            ren = await client.patch("/api/sideload/demo-app.apk", json={"new_name": "renamed-app.apk"})
            assert ren.status_code == 200
            assert ren.json()["name"] == "renamed-app.apk"

            dl = await client.delete("/api/sideload/renamed-app.apk")
            assert dl.status_code == 204
