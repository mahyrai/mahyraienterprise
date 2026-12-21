import { apiFetch, getWorkspace } from "./api.js";

let activeEventSource = null;

export function initRunnerHandlers() {
  document.getElementById("btn-trigger-run").onclick = triggerRun;
}

async function triggerRun() {
  const scenarioId = document.getElementById("runner-scenario-select").value;
  if (!scenarioId) return;

  const env = document.getElementById("runner-env-select").value;
  const rawOverrides = document.getElementById("runner-vars-override").value.trim();
  const varsOverride = rawOverrides ? JSON.parse(rawOverrides) : {};

  const consoleEl = document.getElementById("runner-console");
  const statusPill = document.getElementById("runner-status-pill");
  consoleEl.textContent = "";
  statusPill.textContent = "running";
  statusPill.className = "pill pill-warn";

  const run = await apiFetch("/runs", {
    method: "POST",
    body: JSON.stringify({ scenario_id: scenarioId, env, vars_override: varsOverride }),
  });

  if (activeEventSource) activeEventSource.close();
  activeEventSource = new EventSource(`/runs/${run.id}/stream?ws=${encodeURIComponent(getWorkspace())}`);
  activeEventSource.onmessage = (ev) => {
    consoleEl.textContent += ev.data + "\n";
    consoleEl.scrollTop = consoleEl.scrollHeight;
  };
  activeEventSource.addEventListener("done", async () => {
    activeEventSource.close();
    activeEventSource = null;
    await refreshRunDetails(run.id);
  });
}

async function refreshRunDetails(runId) {
  const run = await apiFetch(`/runs/${runId}`);
  const statusPill = document.getElementById("runner-status-pill");
  statusPill.textContent = run.status;
  statusPill.className = `pill ${run.status === "pass" ? "pill-pass" : "pill-fail"}`;

  const resultsList = document.getElementById("runner-results-list");
  resultsList.innerHTML = "";
  for (const r of run.results || []) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="pill ${r.status === "pass" ? "pill-pass" : "pill-fail"}">${r.status}</span> ${r.scenario_id} (${r.duration_ms ?? 0}ms)`;
    resultsList.appendChild(li);
  }

  const evList = document.getElementById("runner-evidence-list");
  evList.innerHTML = `<a href="/runs/${run.id}/report" target="_blank" class="btn btn-secondary">Open HTML Report</a>`;
  const evidence = await apiFetch(`/runs/${run.id}/evidence`);
  for (const ev of evidence) {
    const a = document.createElement("a");
    a.href = `/evidence/${ev.id}/stream`;
    a.target = "_blank";
    a.className = "btn btn-ghost";
    a.textContent = `${ev.kind}: ${ev.label || ev.id}`;
    evList.appendChild(a);
  }
}
