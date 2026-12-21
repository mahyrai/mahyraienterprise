"""Standalone dark-theme HTML report generator per run."""

from html import escape
from pathlib import Path

from app.models.tenant import Evidence, Run, RunResult, Scenario


def generate_html_report(
    run: Run,
    scenario: Scenario,
    results: list[RunResult],
    evidence_items: list[Evidence],
    output_path: Path,
    tc_titles: dict[str, str] | None = None,
) -> Path:
    """Write a self-contained HTML report for a run."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    titles = tc_titles or {}

    rows_html = []
    for res in results:
        label = escape(titles.get(res.scenario_id, res.scenario_id))
        err = escape(res.error_message or "-")
        rows_html.append(
            f"<tr>"
            f"<td>{label}</td>"
            f"<td class='st-{escape(res.status)}'>{escape(res.status.upper())}</td>"
            f"<td>{escape(res.failure_kind)}</td>"
            f"<td>{res.duration_ms if res.duration_ms is not None else '-'} ms</td>"
            f"<td>{err}</td>"
            f"</tr>"
        )

    ev_html = "".join(
        f"<li><strong>{escape(ev.kind)}</strong>: {escape(ev.label or ev.file_path)}</li>"
        for ev in evidence_items
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>mahyrAI Report — {escape(scenario.code)}</title>
<style>
  body {{ background:#0b0f14; color:#e6edf3; font-family:ui-sans-serif,system-ui,sans-serif; margin:24px; }}
  h1,h2 {{ color:#34d0c3; margin-bottom:8px; }}
  .meta {{ background:#111820; border:1px solid #1f2a37; padding:12px 16px; border-radius:6px; margin-bottom:20px; }}
  table {{ width:100%; border-collapse:collapse; background:#111820; }}
  th,td {{ border:1px solid #1f2a37; padding:8px 10px; text-align:left; font-size:14px; }}
  th {{ color:#34d0c3; }}
  .st-pass {{ color:#3fb950; font-weight:600; }}
  .st-fail, .st-error {{ color:#f85149; font-weight:600; }}
  .st-skip {{ color:#d29922; font-weight:600; }}
</style>
</head>
<body>
  <h1>mahyrAI Execution Report — {escape(scenario.code)}: {escape(scenario.title)}</h1>
  <div class="meta">
    <div><strong>Run ID:</strong> {escape(run.id)}</div>
    <div><strong>Status:</strong> {escape(run.status.upper())} ({escape(run.failure_kind)})</div>
    <div><strong>Environment:</strong> {escape(run.env)} | <strong>Target:</strong> {escape(run.target_type)} | <strong>Trigger:</strong> {escape(run.triggered_by)}</div>
  </div>
  <h2>Test Case Results</h2>
  <table>
    <thead><tr><th>Test Case</th><th>Status</th><th>Failure Kind</th><th>Duration</th><th>Details</th></tr></thead>
    <tbody>{''.join(rows_html) or '<tr><td colspan="5">No results recorded</td></tr>'}</tbody>
  </table>
  <h2>Evidence</h2>
  <ul>{ev_html or '<li>No evidence artifacts</li>'}</ul>
</body>
</html>
"""
    output_path.write_text(html, encoding="utf-8")
    return output_path
