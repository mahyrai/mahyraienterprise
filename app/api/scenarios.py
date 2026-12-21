"""Workspace-scoped Scenario, TestStep, and TestVar CRUD endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.workspace import get_owned_or_404, resolve_workspace
from app.models.tenant import Module, Scenario, TestStep, TestVar, Workspace
from app.schemas.qa import (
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
