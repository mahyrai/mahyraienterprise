"""Workspace-scoped Scenario, TestStep, and TestVar CRUD endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.models.tenant import Module, Scenario, TestStep, TestVar, Workspace
from app.schemas.qa import (
    ModuleOut,
    ScenarioCreate,
    ScenarioOut,
    ScenarioUpdate,
    TestStepIn,
    TestStepOut,
    TestVarIn,
    TestVarOut,
)

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


async def _load_scenario_with_children(db: AsyncSession, scenario: Scenario) -> ScenarioOut:
    steps_res = await db.execute(
        select(TestStep)
        .where(TestStep.scenario_id == scenario.id, TestStep.workspace_id == scenario.workspace_id)
        .order_by(TestStep.step_order.asc())
    )
    vars_res = await db.execute(
        select(TestVar).where(
            TestVar.scenario_id == scenario.id, TestVar.workspace_id == scenario.workspace_id
        )
    )
    out = ScenarioOut.model_validate(scenario)
    out.steps = [TestStepOut.model_validate(s) for s in steps_res.scalars().all()]
    out.vars = [TestVarOut.model_validate(v) for v in vars_res.scalars().all()]
    return out


@router.get("/modules", response_model=list[ModuleOut])
async def list_scenario_modules(
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[Module]:
    """List all modules in the active workspace."""
    result = await db.execute(
        select(Module)
        .where(Module.workspace_id == workspace.id)
        .order_by(Module.sort_order.asc(), Module.created_at.asc())
    )
    return list(result.scalars().all())


@router.get("", response_model=list[ScenarioOut])
async def list_scenarios(
    module_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    scenario_type: str | None = Query(default=None, alias="type"),
    search: str | None = Query(default=None),
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[ScenarioOut]:
    """List scenarios in the active workspace with optional filters."""
    stmt = select(Scenario).where(Scenario.workspace_id == workspace.id)
    if module_id:
        stmt = stmt.where(Scenario.module_id == module_id)
    if status_filter:
        stmt = stmt.where(Scenario.status == status_filter)
    if priority:
        stmt = stmt.where(Scenario.priority == priority)
    if scenario_type:
        stmt = stmt.where(Scenario.type == scenario_type)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Scenario.code.ilike(pattern), Scenario.title.ilike(pattern)))

    stmt = stmt.order_by(Scenario.created_at.asc())
    scenarios = (await db.execute(stmt)).scalars().all()
    return [await _load_scenario_with_children(db, sc) for sc in scenarios]


@router.post("", response_model=ScenarioOut, status_code=status.HTTP_201_CREATED)
async def create_scenario(
    payload: ScenarioCreate,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> ScenarioOut:
    """Create a Test Case or Test Suite with optional inline steps and vars."""
    await get_owned_or_404(db, Module, payload.module_id, workspace.id)
    if payload.suite_id is not None:
        await get_owned_or_404(db, Scenario, payload.suite_id, workspace.id)

    scenario = Scenario(
        workspace_id=workspace.id,
        module_id=payload.module_id,
        suite_id=payload.suite_id,
        code=payload.code,
        title=payload.title,
        type=payload.type,
        status=payload.status,
        priority=payload.priority,
        target_type=payload.target_type,
        target_ref=payload.target_ref,
        expected_result=payload.expected_result,
    )
    db.add(scenario)
    await db.flush()

    for step in payload.steps:
        db.add(
            TestStep(
                workspace_id=workspace.id,
                scenario_id=scenario.id,
                step_order=step.step_order,
                keyword=step.keyword,
                target=step.target,
                value=step.value,
                options_json=step.options_json,
                is_validation=step.is_validation,
            )
        )

    for var in payload.vars:
        db.add(
            TestVar(
                workspace_id=workspace.id,
                scenario_id=scenario.id,
                env=var.env,
                key=var.key,
                value=var.value,
                field_type=var.field_type,
                options_json=var.options_json,
            )
        )

    await db.commit()
    await db.refresh(scenario)
    return await _load_scenario_with_children(db, scenario)


@router.get("/{scenario_id}", response_model=ScenarioOut)
async def get_scenario(
    scenario_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> ScenarioOut:
    """Get a single scenario with steps and vars (anti-IDOR protected)."""
    scenario = await get_owned_or_404(db, Scenario, scenario_id, workspace.id)
    return await _load_scenario_with_children(db, scenario)


@router.patch("/{scenario_id}", response_model=ScenarioOut)
async def update_scenario(
    scenario_id: str,
    payload: ScenarioUpdate,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> ScenarioOut:
    """Update scenario metadata or lifecycle status (e.g. draft -> active)."""
    scenario = await get_owned_or_404(db, Scenario, scenario_id, workspace.id)
    updates = payload.model_dump(exclude_unset=True)
    if "suite_id" in updates and updates["suite_id"] is not None:
        await get_owned_or_404(db, Scenario, updates["suite_id"], workspace.id)

    for field, val in updates.items():
        setattr(scenario, field, val)

    await db.commit()
    await db.refresh(scenario)
    return await _load_scenario_with_children(db, scenario)


@router.put("/{code_or_id}", response_model=ScenarioOut)
async def upsert_scenario_by_code_or_id(
    code_or_id: str,
    payload: dict,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> ScenarioOut:
    """Autosave scenario fields, steps, or vars by code or ID (anti-IDOR protected)."""
    res = await db.execute(
        select(Scenario).where(
            Scenario.workspace_id == workspace.id,
            or_(Scenario.id == code_or_id, Scenario.code == code_or_id),
        )
    )
    scenario = res.scalar_one_or_none()
    if scenario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")

    for field in ("title", "status", "priority", "target_type", "target_ref", "expected_result"):
        if field in payload:
            setattr(scenario, field, payload[field])

    if "vars" in payload and isinstance(payload["vars"], list):
        await db.execute(
            delete(TestVar).where(
                TestVar.scenario_id == scenario.id, TestVar.workspace_id == workspace.id
            )
        )
        for v in payload["vars"]:
            var = TestVarIn.model_validate(v)
            db.add(
                TestVar(
                    workspace_id=workspace.id,
                    scenario_id=scenario.id,
                    env=var.env,
                    key=var.key,
                    value=var.value,
                    field_type=var.field_type,
                    options_json=var.options_json,
                )
            )

    if "steps" in payload and isinstance(payload["steps"], list):
        await db.execute(
            delete(TestStep).where(
                TestStep.scenario_id == scenario.id, TestStep.workspace_id == workspace.id
            )
        )
        for s in payload["steps"]:
            step = TestStepIn.model_validate(s)
            db.add(
                TestStep(
                    workspace_id=workspace.id,
                    scenario_id=scenario.id,
                    step_order=step.step_order,
                    keyword=step.keyword,
                    target=step.target,
                    value=step.value,
                    options_json=step.options_json,
                    is_validation=step.is_validation,
                )
            )

    await db.commit()
    await db.refresh(scenario)
    return await _load_scenario_with_children(db, scenario)


@router.put("/{scenario_id}/steps", response_model=list[TestStepOut])
async def replace_scenario_steps(
    scenario_id: str,
    steps: list[TestStepIn],
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[TestStep]:
    """Replace all steps for a scenario (inline autosave)."""
    scenario = await get_owned_or_404(db, Scenario, scenario_id, workspace.id)
    await db.execute(
        delete(TestStep).where(
            TestStep.scenario_id == scenario.id, TestStep.workspace_id == workspace.id
        )
    )
    created: list[TestStep] = []
    for step in steps:
        row = TestStep(
            workspace_id=workspace.id,
            scenario_id=scenario.id,
            step_order=step.step_order,
            keyword=step.keyword,
            target=step.target,
            value=step.value,
            options_json=step.options_json,
            is_validation=step.is_validation,
        )
        db.add(row)
        created.append(row)
    await db.commit()
    for row in created:
        await db.refresh(row)
    return created


@router.put("/{scenario_id}/vars", response_model=list[TestVarOut])
async def replace_scenario_vars(
    scenario_id: str,
    vars_in: list[TestVarIn],
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> list[TestVar]:
    """Replace all test_vars for a scenario (inline autosave)."""
    scenario = await get_owned_or_404(db, Scenario, scenario_id, workspace.id)
    await db.execute(
        delete(TestVar).where(
            TestVar.scenario_id == scenario.id, TestVar.workspace_id == workspace.id
        )
    )
    created: list[TestVar] = []
    for var in vars_in:
        row = TestVar(
            workspace_id=workspace.id,
            scenario_id=scenario.id,
            env=var.env,
            key=var.key,
            value=var.value,
            field_type=var.field_type,
            options_json=var.options_json,
        )
        db.add(row)
        created.append(row)
    await db.commit()
    for row in created:
        await db.refresh(row)
    return created


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scenario(
    scenario_id: str,
    workspace: Workspace = Depends(resolve_workspace),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a workspace-owned scenario."""
    scenario = await get_owned_or_404(db, Scenario, scenario_id, workspace.id)
    await db.delete(scenario)
    await db.commit()
