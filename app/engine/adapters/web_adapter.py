"""Playwright Web target adapter (Chrome & Firefox) with smart readiness helpers."""

import asyncio
from typing import Any

from app.engine.adapters.base import ExecutionContext, interpolate_vars
from app.engine.exceptions import AssertionFailure, EnvironmentFailure

_POPUP_DISMISS_SELECTORS = (
    "button:has-text('Accept')",
    "button:has-text('Accept All')",
    "button:has-text('Close')",
    "[aria-label='Close']",
)


class WebPlaywrightAdapter:
    """Executes Web keyword steps via Playwright Chrome or Firefox."""

    def __init__(self, browser_name: str = "chromium", headless: bool = True) -> None:
        self.browser_name = browser_name
        self.headless = headless
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None

    async def _ensure_page(self, ctx: ExecutionContext) -> Any:
        if self._page is not None:
            return self._page
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:
            raise EnvironmentFailure(
                "Playwright is not installed. Run: pip install playwright && playwright install"
            ) from exc

        try:
            self._playwright = await async_playwright().start()
            launcher = getattr(self._playwright, self.browser_name)
            self._browser = await launcher.launch(headless=self.headless)
            ctx.evidence_dir.mkdir(parents=True, exist_ok=True)
            self._context = await self._browser.new_context(
                record_video_dir=str(ctx.evidence_dir / "raw_video")
            )
            self._page = await self._context.new_page()
            return self._page
        except Exception as exc:
            raise EnvironmentFailure(f"Failed to launch {self.browser_name}: {exc}") from exc

    async def _dismiss_blocking_popups(self, page: Any) -> None:
        for selector in _POPUP_DISMISS_SELECTORS:
            try:
                loc = page.locator(selector).first
                if await loc.is_visible(timeout=250):
                    await loc.click(timeout=500)
            except Exception:
                continue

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
        page = await self._ensure_page(ctx)

        if kw == "open_url":
            if not resolved_target:
                raise EnvironmentFailure("open_url requires a target URL")
            resp = await page.goto(resolved_target, wait_until="load")
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            await asyncio.sleep(0.25)
            await self._dismiss_blocking_popups(page)
            if resp is not None and resp.status >= 400:
                raise EnvironmentFailure(f"Page returned HTTP {resp.status} for {resolved_target}")
            return {"url": page.url}

        if kw == "click":
            await page.locator(resolved_target).first.click(timeout=10000)
            return {"clicked": resolved_target}

        if kw == "fill":
            await page.locator(resolved_target).first.fill(resolved_value or "", timeout=10000)
            return {"filled": resolved_target}

        if kw == "wait_ms":
            await asyncio.sleep(int(resolved_value or 500) / 1000.0)
            return None

        if kw == "assert_visible":
            visible = await page.locator(resolved_target).first.is_visible()
            if not visible:
                raise AssertionFailure(f"Element not visible: {resolved_target}")
            return {"visible": resolved_target}

        if kw == "assert_text":
            actual = await page.locator(resolved_target).first.inner_text(timeout=10000)
            if (resolved_value or "") not in actual:
                raise AssertionFailure(
                    f"Expected text '{resolved_value}' in '{resolved_target}', got '{actual}'"
                )
            return {"text": actual}

        if kw == "val_screenshot":
            ctx.evidence_dir.mkdir(parents=True, exist_ok=True)
            raw_path = ctx.evidence_dir / f"VAL_{len(ctx.artifacts) + 1}.png"
            bbox = None
            if resolved_target:
                try:
                    bbox = await page.locator(resolved_target).first.bounding_box(timeout=3000)
                except Exception:
                    bbox = None
            await page.screenshot(path=str(raw_path))
            return {"raw_screenshot": str(raw_path), "bbox": bbox, "label": resolved_value or "VAL"}

        raise EnvironmentFailure(f"Unsupported Web keyword: {keyword}")

    async def capture_failure_diagnostics(self, ctx: ExecutionContext, prefix: str) -> None:
        if self._page is None:
            return
        ctx.evidence_dir.mkdir(parents=True, exist_ok=True)
        shot_path = ctx.evidence_dir / f"{prefix}_failure.png"
        dom_path = ctx.evidence_dir / f"{prefix}_dom.html"
        try:
            await self._page.screenshot(path=str(shot_path))
            ctx.artifacts.append(
                {
                    "kind": "screenshot",
                    "label": f"{prefix}_failure",
                    "file_path": str(shot_path),
                    "mime_type": "image/png",
                    "size_bytes": shot_path.stat().st_size,
                }
            )
        except Exception:
            pass
        try:
            html = await self._page.content()
            dom_path.write_text(f"<!-- URL: {self._page.url} -->\n{html}", encoding="utf-8")
            ctx.artifacts.append(
                {
                    "kind": "dom_xml",
                    "label": f"{prefix}_dom",
                    "file_path": str(dom_path),
                    "mime_type": "text/html",
                    "size_bytes": dom_path.stat().st_size,
                }
            )
        except Exception:
            pass

    async def close(self) -> None:
        for obj, method in (
            (self._context, "close"),
            (self._browser, "close"),
            (self._playwright, "stop"),
        ):
            if obj is not None:
                try:
                    await getattr(obj, method)()
                except Exception:
                    pass
