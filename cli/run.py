"""CLI runner sharing the exact execution and evidence pipeline as the UI."""

import argparse
import asyncio
import json
import sys

from app.core.db import AsyncSessionLocal, Base, engine
from app.core.workspace import ensure_default_workspace
from app.engine.runner import execute_run
from app.models.tenant import Run, Scenario, Workspace
from sqlalchemy import select


async def run_from_cli(
    scenario_id: str,
    env: str = "dev",
    workspace_slug: str = "default",
    vars_override: dict | None = None,
) -> int:
    """Create and execute a Run from CLI, recording into the shared DB."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        if workspace_slug == "default":
            ws = await ensure_default_workspace(db)
        else:
            res = await db.execute(select(Workspace).where(Workspace.slug == workspace_slug))
            ws = res.scalar_one_or_none()
            if ws is None:
                print(f"Workspace not found: {workspace_slug}", file=sys.stderr)
                return 2

        sc = (
            await db.execute(
                select(Scenario).where(Scenario.id == scenario_id, Scenario.workspace_id == ws.id)
            )
        ).scalar_one_or_none()
        if sc is None:
            print(f"Scenario not found: {scenario_id}", file=sys.stderr)
            return 2

        run = Run(
            workspace_id=ws.id,
            scenario_id=sc.id,
            triggered_by="cli",
            env=env,
            target_type=sc.target_type,
            vars_override_json=vars_override,
            status="queued",
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        run_id = run.id

    await execute_run(run_id, AsyncSessionLocal)

    async with AsyncSessionLocal() as db:
        final_run = await db.get(Run, run_id)
        print(f"Run {run_id} finished: status={final_run.status} report={final_run.report_path}")
        return 0 if final_run.status == "pass" else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a mahyrAI scenario or suite from CLI")
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--env", default="dev", choices=["dev", "stg"])
    parser.add_argument("--workspace", default="default")
    parser.add_argument("--vars", default="{}", help="JSON object of variable overrides")
    args = parser.parse_args()
    exit_code = asyncio.run(
        run_from_cli(
            scenario_id=args.scenario_id,
            env=args.env,
            workspace_slug=args.workspace,
            vars_override=json.loads(args.vars) or None,
        )
    )
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
