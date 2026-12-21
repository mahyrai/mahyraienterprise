# mahyrAI — Official UI Design System & Layout Specification

> Source of truth for tokens: [`frontend/css/mahyrai-tokens.css`](frontend/css/mahyrai-tokens.css)  
> Layout & component styles: [`frontend/css/theme.css`](frontend/css/theme.css)

## 1. Visual Identity & Principles
- **Aesthetic:** Clean, functional, left-aligned engineering work tool. Start minimal and add controls only when needed — never over-design or use symmetrical marketing cards / neon glow clutter.
- **Dual Theme (Light Default + Dark Toggle):**
  - Switchable via `[data-theme="dark"]` attribute on `<html>` with a compact header toggle button.
  - **Light Theme:** Warm off-white canvas (`#f6f6f4`), crisp white cards (`#ffffff`), subtle warm borders (`#e6e6e2`), deep ink text (`#131316`), muted secondary (`#646468`), teal brand (`#0f7a6b`) / accent (`#10b095`).
  - **Dark Theme:** Deep charcoal canvas (`#0f1115`), elevated cards (`#171a21`), secondary surfaces (`#1f242e`), cool slate borders (`#2a303d`), high-contrast text (`#eef1f6`), bright teal accent (`#34d0c3`).
- **Semantic Status Colors:**
  - Passed / Healthy: green (`#1a7e4c` light / `#3ecf8e` dark) + soft tint background.
  - Failed / Error / High Priority: crimson (`#e02444` light / `#ff6b81` dark) + soft tint background.
  - Running / Warning / Draft / Skipped: amber (`#b87a14` light / `#f5b942` dark) + soft tint background.
- **Typography:**
  - UI Sans: `'Inter', system-ui, -apple-system, sans-serif` (`14px` body, `1.6` line-height).
  - Monospace (TC codes, logs, console, serials, JSON): `'JetBrains Mono', ui-monospace, Menlo, Consolas, monospace` (`11.5px–12px`).
- **Brand Assets:** `frontend/assets/logo-mark.png` (`height: 30px; width: auto;`) + `frontend/assets/favicon.png`.

## 2. Application Shell & Layout Geometry
- **Full-Viewport Shell (`100vh`):** `body` uses `display: flex; flex-direction: column; overflow: hidden;` so the header/tabs stay anchored and each working pane scrolls independently.
- **Glass Sticky Header (`56px`):** Translucent surface with `backdrop-filter: blur(14px)` and bottom `1px` border.
- **Navigation Bar:** Minimal bottom-border tab bar (`border-bottom: 2px solid var(--brand)` for active tab), full width (`--maxw: 100%`, horizontal padding `24px`).

## 3. Core Screen Patterns
- **A. Test Cases & Suites Table:** Sticky-header table, `Test Suites` vs `Test Cases` section separators, inline expandable 3-column `.detail-grid` (`Steps | Test Data | Expected Result`) with debounced autosave.
- **B. Dedicated Runner Page:** Focus card with Device/Browser Picker, Email ACK modal, `RUN ⇄ RUNNING` button, 2-pane Suite Runner (`Console` with overlay 3-column TC detail drawer + `History` split pane with Range/HEAD video player, `VALIDASI` badges, and lightbox).
- **C. AI Assistant Workspace (Phase 2):** 2-column grid (`250px` session sidebar + `1fr` chat workspace) with collapsible thinking/tool `<details>` pills, media chips, and model/effort picker.
