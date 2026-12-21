"""Base adapter contract and shared execution context."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, Protocol

_VAR_PATTERN = re.compile(r"\{\{(\w+)\}\}")


def interpolate_vars(text: str | None, vars_map: dict[str, Any]) -> str | None:
    """Replace {{var}} placeholders with values from vars_map."""
    if text is None:
        return None
    return _VAR_PATTERN.sub(
        lambda m: str(vars_map.get(m.group(1), m.group(0))),
        text,
    )


@dataclass
class ExecutionContext:
    """Mutable runtime context passed across steps of a scenario execution."""

    run_id: str
    workspace_id: str
    env: str
    vars: dict[str, Any]
    evidence_dir: Path
    allow_destructive: bool = False
    log_cb: Callable[[str], Awaitable[None]] | None = None
    pause_cb: Callable[[str], Awaitable[str | None]] | None = None
    last_response: Any = None
    last_response_elapsed_ms: int = 0
    artifacts: list[dict[str, Any]] = field(default_factory=list)

    async def log(self, message: str) -> None:
        if self.log_cb is not None:
            await self.log_cb(message)


class TargetAdapter(Protocol):
    """Unified interface for Web, API, DB, and Mobile target adapters."""

    async def execute_step(
        self,
        keyword: str,
        target: str | None,
        value: str | None,
        options: dict[str, Any] | None,
        ctx: ExecutionContext,
    ) -> dict[str, Any] | None: ...

    async def capture_failure_diagnostics(self, ctx: ExecutionContext, prefix: str) -> None: ...

    async def close(self) -> None: ...
