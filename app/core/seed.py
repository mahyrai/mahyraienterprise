"""Idempotent startup seeding for default workspace devices and sample suites."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Device, Module, Scenario, TestStep, TestVar, Workspace


async def seed_default_workspace_data(db: AsyncSession, workspace: Workspace) -> None:
    """Seed default devices and 2 working sample suites (Web + API) if workspace is empty."""
    existing_dev = (
        await db.execute(select(Device.id).where(Device.workspace_id == workspace.id).limit(1))
    ).scalar_one_or_none()
    if existing_dev is None:
        db.add_all(
            [
                Device(
                    workspace_id=workspace.id,
                    name="API / httpx",
                    provider="api",
                    identifier="api:httpx",
                    status="online",
                    capabilities_json={"platform": "api"},
                ),
                Device(
                    workspace_id=workspace.id,
                    name="Chrome Headless",
                    provider="web_headless",
                    identifier="web:chromium",
                    status="online",
                    capabilities_json={"platform": "web", "browser": "chromium", "headless": True},
                ),
                Device(
                    workspace_id=workspace.id,
                    name="Firefox Headless",
                    provider="web_headless",
                    identifier="web:firefox",
                    status="online",
                    capabilities_json={"platform": "web", "browser": "firefox", "headless": True},
                ),
            ]
        )

    existing_mod = (
        await db.execute(select(Module.id).where(Module.workspace_id == workspace.id).limit(1))
    ).scalar_one_or_none()
    if existing_mod is not None:
        await db.commit()
        return

    web_mod = Module(workspace_id=workspace.id, name="Web App", slug="web-app", sort_order=1)
    api_mod = Module(workspace_id=workspace.id, name="API Suite", slug="api-suite", sort_order=2)
    db.add_all([web_mod, api_mod])
    await db.flush()

    # 1. Web Playwright Suite
    web_suite = Scenario(
        workspace_id=workspace.id,
        module_id=web_mod.id,
        code="WEB-SUITE-01",
        title="Checkout & Landing E2E Suite",
        type="suite",
        status="active",
        priority="high",
        target_type="web",
        expected_result="All web landing and heading assertions pass with VAL_ evidence.",
    )
    db.add(web_suite)
    await db.flush()

    web_tc1 = Scenario(
        workspace_id=workspace.id,
        module_id=web_mod.id,
        suite_id=web_suite.id,
        code="WEB-AUTH-001",
        title="Landing Page Readiness & VAL Screenshot",
        type="tc",
        status="active",
        priority="high",
        target_type="web",
        expected_result="Page loads with HTTP 200, visible body, and VAL_ screenshot captured.",
    )
    web_tc2 = Scenario(
        workspace_id=workspace.id,
        module_id=web_mod.id,
        suite_id=web_suite.id,
        code="WEB-CHK-002",
        title="Verify Primary Heading Text",
        type="tc",
        status="active",
        priority="medium",
        target_type="web",
        expected_result="H1 displays expected domain heading.",
    )
    web_draft = Scenario(
        workspace_id=workspace.id,
        module_id=web_mod.id,
        code="WEB-AUTH-003",
        title="Invalid Password Shows Inline Error",
        type="tc",
        status="draft",
        priority="medium",
        target_type="web",
        expected_result="Inline error banner appears without page crash.",
    )
    db.add_all([web_tc1, web_tc2, web_draft])
    await db.flush()

    db.add_all(
        [
            TestStep(workspace_id=workspace.id, scenario_id=web_tc1.id, step_order=1, keyword="open_url", target="{{base_url}}"),
            TestStep(workspace_id=workspace.id, scenario_id=web_tc1.id, step_order=2, keyword="assert_visible", target="body", is_validation=True),
            TestStep(workspace_id=workspace.id, scenario_id=web_tc1.id, step_order=3, keyword="val_screenshot", target="h1", value="Landing Heading", is_validation=True),
            TestVar(workspace_id=workspace.id, scenario_id=web_tc1.id, env="dev", key="base_url", value="https://example.com", field_type="text"),
            TestVar(workspace_id=workspace.id, scenario_id=web_tc1.id, env="dev", key="record_video", value="true", field_type="checkbox"),
            TestStep(workspace_id=workspace.id, scenario_id=web_tc2.id, step_order=1, keyword="open_url", target="{{base_url}}"),
            TestStep(workspace_id=workspace.id, scenario_id=web_tc2.id, step_order=2, keyword="assert_text", target="h1", value="Example Domain", is_validation=True),
            TestVar(workspace_id=workspace.id, scenario_id=web_tc2.id, env="dev", key="base_url", value="https://example.com", field_type="text"),
            TestStep(workspace_id=workspace.id, scenario_id=web_draft.id, step_order=1, keyword="open_url", target="{{base_url}}"),
            TestStep(workspace_id=workspace.id, scenario_id=web_draft.id, step_order=2, keyword="assert_visible", target="h1"),
        ]
    )

    # 2. API Suite (targets local /api/health & /api/workspace for instant live verification)
    api_suite = Scenario(
        workspace_id=workspace.id,
        module_id=api_mod.id,
        code="API-SUITE-01",
        title="Core Platform API Health Suite",
        type="suite",
        status="active",
        priority="critical",
        target_type="api",
        expected_result="Healthcheck and workspace endpoints return HTTP 200 with valid JSON.",
    )
    db.add(api_suite)
    await db.flush()

    api_tc1 = Scenario(
        workspace_id=workspace.id,
        module_id=api_mod.id,
        suite_id=api_suite.id,
        code="API-HLT-001",
        title="Health Endpoint Returns OK",
        type="tc",
        status="active",
        priority="critical",
        target_type="api",
        expected_result="GET /api/health returns 200 with status=ok.",
    )
    api_tc2 = Scenario(
        workspace_id=workspace.id,
        module_id=api_mod.id,
        suite_id=api_suite.id,
        code="API-WSP-002",
        title="Workspace Endpoint Resolves Default",
        type="tc",
        status="active",
        priority="high",
        target_type="api",
        expected_result="GET /api/workspace returns 200 with slug=default.",
    )
    db.add_all([api_tc1, api_tc2])
    await db.flush()

    db.add_all(
        [
            TestStep(workspace_id=workspace.id, scenario_id=api_tc1.id, step_order=1, keyword="api_request", target="{{base_url}}/api/health"),
            TestStep(workspace_id=workspace.id, scenario_id=api_tc1.id, step_order=2, keyword="assert_status", value="200", is_validation=True),
            TestStep(workspace_id=workspace.id, scenario_id=api_tc1.id, step_order=3, keyword="assert_json_contains", target="status", value="ok", is_validation=True),
            TestVar(workspace_id=workspace.id, scenario_id=api_tc1.id, env="dev", key="base_url", value="http://127.0.0.1:8000", field_type="text"),
            TestStep(workspace_id=workspace.id, scenario_id=api_tc2.id, step_order=1, keyword="api_request", target="{{base_url}}/api/workspace"),
            TestStep(workspace_id=workspace.id, scenario_id=api_tc2.id, step_order=2, keyword="assert_status", value="200", is_validation=True),
            TestStep(workspace_id=workspace.id, scenario_id=api_tc2.id, step_order=3, keyword="assert_json_contains", target="slug", value="default", is_validation=True),
            TestVar(workspace_id=workspace.id, scenario_id=api_tc2.id, env="dev", key="base_url", value="http://127.0.0.1:8000", field_type="text"),
        ]
    )

    await db.commit()
