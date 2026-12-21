"""HTTP/REST API target adapter built on httpx."""

import json
import time
from typing import Any

import httpx

from app.engine.adapters.base import ExecutionContext, interpolate_vars
from app.engine.exceptions import AssertionFailure, EnvironmentFailure


class ApiAdapter:
    """Executes API keyword steps against HTTP endpoints."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=30.0)

    async def execute_step(
        self,
        keyword: str,
        target: str | None,
        value: str | None,
        options: dict[str, Any] | None,
        ctx: ExecutionContext,
    ) -> dict[str, Any] | None:
        kw = keyword.lower()
        resolved_target = interpolate_vars(target, ctx.vars)
        resolved_value = interpolate_vars(value, ctx.vars)
        opts = options or {}

        if kw == "api_request":
            method = str(opts.get("method", "GET")).upper()
            if not resolved_target:
                raise EnvironmentFailure("api_request requires a target URL")
            headers = opts.get("headers") or {}
            json_body = None
            if resolved_value:
                try:
                    json_body = json.loads(resolved_value)
                except json.JSONDecodeError:
                    json_body = None
            t0 = time.monotonic()
            try:
                resp = await self._client.request(
                    method,
                    resolved_target,
                    headers=headers,
                    json=json_body,
                    content=None if json_body is not None else resolved_value,
                )
            except httpx.HTTPError as exc:
                raise EnvironmentFailure(f"API request failed: {exc}") from exc
            elapsed_ms = int((time.monotonic() - t0) * 1000)
            ctx.last_response = resp
            ctx.last_response_elapsed_ms = elapsed_ms
            return {"status_code": resp.status_code, "elapsed_ms": elapsed_ms}

        if kw == "assert_status":
            if ctx.last_response is None:
                raise EnvironmentFailure("No prior API response to assert status against")
            expected = int(resolved_value or 200)
            actual = ctx.last_response.status_code
            if actual != expected:
                raise AssertionFailure(f"Expected status {expected}, got {actual}")
            return {"status_code": actual}

        if kw == "assert_json_contains":
            if ctx.last_response is None:
                raise EnvironmentFailure("No prior API response to assert JSON against")
            try:
                data = ctx.last_response.json()
            except ValueError as exc:
                raise AssertionFailure(f"Response body is not valid JSON: {exc}") from exc
            key_path = resolved_target or ""
            current: Any = data
            for part in [p for p in key_path.split(".") if p]:
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    raise AssertionFailure(f"JSON path '{key_path}' not found")
            if resolved_value is not None and str(current) != str(resolved_value):
                raise AssertionFailure(
                    f"JSON path '{key_path}' expected '{resolved_value}', got '{current}'"
                )
            return {"matched": current}

        if kw == "assert_response_time_ms":
            if ctx.last_response is None:
                raise EnvironmentFailure("No prior API response to assert timing against")
            max_ms = int(resolved_value or 2000)
            elapsed_ms = ctx.last_response_elapsed_ms
            if elapsed_ms > max_ms:
                raise AssertionFailure(f"Response took {elapsed_ms}ms (> {max_ms}ms)")
            return {"elapsed_ms": elapsed_ms}

        raise EnvironmentFailure(f"Unsupported API keyword: {keyword}")

    async def capture_failure_diagnostics(self, ctx: ExecutionContext, prefix: str) -> None:
        if ctx.last_response is None:
            return
        ctx.evidence_dir.mkdir(parents=True, exist_ok=True)
        dump_path = ctx.evidence_dir / f"{prefix}_response.txt"
        content = (
            f"URL: {ctx.last_response.url}\n"
            f"Status: {ctx.last_response.status_code}\n"
            f"Body:\n{ctx.last_response.text[:8000]}\n"
        )
        dump_path.write_text(content, encoding="utf-8")
        ctx.artifacts.append(
            {
                "kind": "log",
                "label": f"{prefix}_response",
                "file_path": str(dump_path),
                "mime_type": "text/plain",
                "size_bytes": dump_path.stat().st_size,
            }
        )

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()
