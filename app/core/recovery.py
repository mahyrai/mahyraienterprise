"""Startup orphan recovery for interrupted runs, device locks, and AI sessions."""

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import AISession, Device, Run


async def recover_orphaned_sessions(db: AsyncSession) -> dict[str, int]:
    """Mark orphaned 'running' runs and AI sessions as 'error' and release stale device locks."""
    now = datetime.now(timezone.utc)

    orphan_run_ids_result = await db.execute(
        select(Run.id).where(Run.status.in_(["running", "paused_input"]))
    )
    orphan_run_ids = list(orphan_run_ids_result.scalars().all())

    runs_recovered = 0
    devices_unlocked = 0
    if orphan_run_ids:
        run_res = await db.execute(
            update(Run)
            .where(Run.id.in_(orphan_run_ids))
            .values(
                status="error",
                failure_kind="environment",
                error_message="Recovered orphaned active run on server startup",
                finished_at=now,
            )
        )
        runs_recovered = run_res.rowcount or 0

        dev_res = await db.execute(
            update(Device)
            .where(Device.locked_by_run_id.in_(orphan_run_ids))
            .values(status="online", locked_by_run_id=None)
        )
        devices_unlocked = dev_res.rowcount or 0

    ai_res = await db.execute(
        update(AISession)
        .where(AISession.status == "running")
        .values(status="error", active_turn_token=None, updated_at=now)
    )
    ai_sessions_recovered = ai_res.rowcount or 0

    await db.commit()
    return {
        "runs_recovered": runs_recovered,
        "devices_unlocked": devices_unlocked,
        "ai_sessions_recovered": ai_sessions_recovered,
    }
