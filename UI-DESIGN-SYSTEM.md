# mahyrAI — UI Design System & Layout Specification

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
- **Brand Assets:** `logo-mark.png` (Light theme) automatically swapped to `mahyrAI-icon-mono-white.png` (Dark theme), rendered at `height: 30px; width: auto;` next to `16px` bold title + `10px` muted tagline, plus `logo.png` (full logo) and `favicon.png`.

## 2. Application Shell & Layout Geometry
- **Full-Viewport Shell (`100vh`):** `body` uses `display: flex; flex-direction: column; overflow: hidden;` so the header/tabs stay anchored and each working pane scrolls independently.
- **Glass Sticky Header (`56px`):** Translucent surface with `backdrop-filter: blur(14px)` and bottom `1px` border. Left: logo + title/tagline. Right: workspace/device picker, theme toggle, utility controls.
- **Navigation Bar:** Minimal bottom-border tab bar (`border-bottom: 2px solid var(--brand)` for active tab), full width (`--maxw: 100%`, horizontal padding `24px`).

## 3. Core Screen Patterns

### A. Test Cases & Suites Table (Module Tabs)
- **Toolbar:** Search input (`260px`), module/priority filters, live run status hint, and right-aligned summary counters (`Total TC`, `Ready / Ever Passed`).
- **Sticky-Header Table:**
  - Columns: `Expand (▸/▾)` · `#` · `Scenario / Suite` (uppercase bold title + monospace code + status dot) · `Actions (▶)` opening the dedicated Runner page.
  - **Section Separators:** Subtle uppercase group rows (`Test Suites` vs. `Test Cases`) with rounded pill badges (`SUITE`).
  - **Inline Expandable Detail Row:** Full-width 3-column grid (`grid-template-columns: repeat(3, minmax(0, 1fr))`, stacking to 1 column under `900px`) inside rounded cards (`.pop`, `10px` radius):
    1. **Steps** — numbered list.
    2. **Test Data** — inline editable inputs & horizontal checkboxes with debounced autosave (fixed/locked options shown muted + disabled).
    3. **Expected Result** — human-readable bullet/numbered list.

### B. Dedicated Runner Page (`/runner`)
- **Top Focus Card:** Target TC/Suite title, monospace code, tags, right-aligned **Device/Browser Picker** (custom dropdown with model + monospace serial + checkmark + status dot), **Share**, **Email ACK** button, and primary **`RUN` ⇄ `RUNNING`** button (switches to amber with blinking dot & disabled state while executing).
- **Main Pane Tabs:** `Console` and `History`.
- **2-Pane Suite Runner (Console Tab):**
  - Left pane (`32%`, `240px–360px`, hidden for single-TC runs): live list of child TCs showing status icons (`○ / ▶ / ✓ / ✕`), monospace code, and title. Clicking any TC opens a **3-column horizontal detail drawer** (`Steps | Test Data | Expected Result`) overlaid cleanly (`position: absolute; inset: 0`) over the console pane with a close button.
  - Right pane (`flex: 1`): live auto-scrolling monospace console with color-coded `pass` / `fail` / `dim` lines and formatted `[step]`, `[validasi]`, `[TC]` entries.
- **History & Report Split Pane (History Tab):**
  - Left (`38%`, max `360px`): scrollable run list with status dot, badge, timestamp, and duration.
  - Right: formatted run log + **Evidence Report** column (HTML5 video player supporting Range/HEAD streaming, thumbnail gallery with lightbox modal, green `VALIDASI` badges for `VAL_` screenshots, and an empty-state card when no video exists).
- **Email ACK Modal:** Centered modal (`max-width: 780px`, `90vh`) previewing the standalone HTML report with copy/send actions.

### C. AI Assistant Workspace (AI Tab)
- **Gemini-Style 2-Column Grid:** Collapsible `250px` left session sidebar (minimal rows: status dot + auto-generated title + `⋯` kebab menu + `+` new session button) and wide `1fr` chat workspace.
- **Message Hierarchy:**
  - User messages: right-aligned soft-accent pill (`max-width: 85%`).
  - AI replies: **full-width** (`align-self: stretch; max-width: none`) card with readable typography and styled inline code/blocks.
  - Thinking & Tool steps: compact collapsible `<details>` pills (`▸` / `▾`) with concise status badges (`✓` / `⚠️ Failed`).
  - Persistent 3-dot pulsing loader (`align-self: flex-start`) during streaming/tool gaps.
- **Composer:** Textarea + media attachment upload (image/PDF preview chips) + one-click failed-run context button + compact **Model Picker & Effort Toggle** popover + Send/Stop button.