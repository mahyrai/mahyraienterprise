"""Unified keyword execution loop with logging, safety gate, and pause support."""

from typing import Any

from app.engine.adapters.base import ExecutionContext, TargetAdapter, interpolate_vars
from app.engine.exceptions import ExecutionFailure, SafetyGateBlocked
from app.engine.safety import is_destructive_step
from app.models.tenant import TestStep


async def execute_steps(
    steps: list[TestStep],
    adapter: TargetAdapter,
    ctx: ExecutionContext,
    tc_code: str,
) -> None:
    """Execute ordered keyword steps for a single Test Case."""
    await ctx.log(f"[TC] {tc_code} started ({len(steps)} steps)")
    for step in sorted(steps, key=lambda s: s.step_order):
        if is_destructive_step(step.keyword, step.target, step.value, step.options_json):
            if not ctx.allow_destructive:
                raise SafetyGateBlocked(
                    f"Blocked destructive step #{step.step_order} ({step.keyword})"
                )

        if step.keyword.lower() == "pause_for_human":
            prompt = step.value or step.target or "Waiting for human input (OTP/CAPTCHA)"
            await ctx.log(f"[step] #{step.step_order} pause_for_human: {prompt}")
            if ctx.pause_cb is not None:
                human_val = await ctx.pause_cb(prompt)
                if human_val is not None and step.target:
                    ctx.vars[step.target] = human_val
            continue

        tag = "[validasi]" if step.is_validation or step.keyword.lower().startswith("assert_") else "[step]"
        display_target = interpolate_vars(step.target, ctx.vars) or "-"
        await ctx.log(f"{tag} #{step.step_order} {step.keyword} target={display_target}")

        try:
            result = await adapter.execute_step(
                step.keyword,
                step.target,
                step.value,
                step.options_json,
                ctx,
            )
            if result and "raw_screenshot" in result:
                ctx.artifacts.append(
                    {
                        "kind": "val_screenshot",
                        "label": result.get("label", "VAL"),
                        "file_path": result["raw_screenshot"],
                        "bbox": result.get("bbox"),
                        "mime_type": "image/png",
                    }
                )
        except ExecutionFailure:
            await adapter.capture_failure_diagnostics(ctx, f"{tc_code}_step{step.step_order}")
            raise
        except Exception as exc:
            await adapter.capture_failure_diagnostics(ctx, f"{tc_code}_step{step.step_order}")
            raise ExecutionFailure(str(exc)) from exc

    await ctx.log(f"[TC] {tc_code} passed")
