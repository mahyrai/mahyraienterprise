import { apiFetch, getWorkspace } from "./api.js";
import { buildPopGrid } from "./scenarios.js";

let allScenarios = [];
let activeScenario = null;
let lastRunId = null;
let activeEventSource = null;

export function setRunnerScenarios(scenarios) {
  allScenarios = scenarios;
  const sel = document.getElementById("runner-scenario-select");
  const prev = sel.value;
  sel.innerHTML = "";
  for (const sc of scenarios) {
    const opt = document.createElement("option");
    opt.value = sc.id;
    opt.textContent = `${sc.code} — ${sc.title}`;
    sel.appendChild(opt);
  }
  if (prev) sel.value = prev;
  if (!activeScenario && scenarios.length) selectRunnerTarget(scenarios[0]);
}

export function selectRunnerTarget(sc) {
  activeScenario = sc;
  document.getElementById("runner-scenario-select").value = sc.id;
  document.getElementById("runner-target-title").textContent = sc.title;
  document.getElementById("runner-target-code").textContent = sc.code;
  const tag = document.getElementById("runner-target-tag");
  tag.textContent = `${sc.type.toUpperCase()} · ${sc.target_type}`;
  tag.classList.remove("hidden");
  document.getElementById("runner-target-sub").textContent = sc.expected_result || "Ready to execute";

  const sidebar = document.getElementById("suite-sidebar");
  if (sc.type === "suite") {
    const children = allScenarios.filter((c) => c.suite_id === sc.id);
    sidebar.classList.remove("hidden");
    renderSuiteSidebar(children, {});
  } else {
    sidebar.classList.add("hidden");
  }
}

function renderSuiteSidebar(children, statusById) {
  const sidebar = document.getElementById("suite-sidebar");
  sidebar.innerHTML = "";
  for (const tc of children) {
    const st = statusById[tc.id] || "pending";
    const icon = st === "pass" ? "✓" : st === "fail" || st === "error" ? "✕" : st === "running" ? "▶" : "○";
    const cls = st === "pass" ? "log-pass" : st === "fail" || st === "error" ? "log-fail" : "log-dim";
    const div = document.createElement("div");
    div.className = "suite-item";
    div.innerHTML = `<span class="${cls}">${icon}</span><span class="mono muted">${tc.code}</span><span>${tc.title}</span>`;
    div.onclick = () => {
      document.getElementById("overlay-tc-title").textContent = `${tc.code} — ${tc.title}`;
      const gridWrap = document.getElementById("overlay-pop-grid");
      gridWrap.innerHTML = "";
      gridWrap.appendChild(buildPopGrid(tc));
      document.getElementById("suite-detail-overlay").classList.remove("hidden");
    };
    sidebar.appendChild(div);
  }
}

function appendConsoleLine(text) {
  const box = document.getElementById("runner-console");
  const span = document.createElement("span");
  if (text.includes("passed")) span.className = "log-pass";
  else if (text.includes("failed") || text.includes("error")) span.className = "log-fail";
  else if (text.includes("[step]")) span.className = "log-dim";
  span.textContent = text + "\n";
  box.appendChild(span);
  box.scrollTop = box.scrollHeight;
}

export function initRunnerHandlers() {
  document.getElementById("runner-scenario-select").onchange = (e) => {
    const found = allScenarios.find((s) => s.id === e.target.value);
    if (found) selectRunnerTarget(found);
  };
  document.getElementById("btn-close-overlay").onclick = () => {
    document.getElementById("suite-detail-overlay").classList.add("hidden");
  };
  document.querySelectorAll(".subtab-btn").forEach((btn) => {
    btn.onclick = () => {
      document.querySelectorAll(".subtab-btn").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".runner-pane-tab").forEach((p) => {
        p.classList.toggle("active", p.id === `subtab-${btn.dataset.subtab}`);
      });
      if (btn.dataset.subtab === "history") loadHistory();
    };
  });

  document.getElementById("btn-trigger-run").onclick = triggerRun;
  document.getElementById("btn-email-ack").onclick = openAckModal;
  document.getElementById("btn-close-ack").onclick = () => document.getElementById("ack-modal").classList.add("hidden");
  document.getElementById("btn-close-lightbox").onclick = () => document.getElementById("lightbox-modal").classList.add("hidden");
  document.getElementById("btn-copy-ack-link").onclick = () => {
    if (lastRunId) navigator.clipboard?.writeText(`${location.origin}/runs/${lastRunId}/report`);
  };
}

async function triggerRun() {
  if (!activeScenario) return;
  const btn = document.getElementById("btn-trigger-run");
  btn.disabled = true;
  btn.className = "btn btn-running";
  btn.innerHTML = `<span class="dot dot-warn blink"></span> RUNNING`;

  document.getElementById("runner-console").innerHTML = "";
  const env = document.getElementById("runner-env-select").value;
  const rawOverrides = document.getElementById("runner-vars-override").value.trim();
  const varsOverride = rawOverrides ? JSON.parse(rawOverrides) : {};

  const run = await apiFetch("/runs", {
    method: "POST",
    body: JSON.stringify({ scenario_id: activeScenario.id, env, vars_override: varsOverride }),
  });
  lastRunId = run.id;

  if (activeEventSource) activeEventSource.close();
  activeEventSource = new EventSource(`/runs/${run.id}/stream?ws=${encodeURIComponent(getWorkspace())}`);
  activeEventSource.onmessage = (ev) => appendConsoleLine(ev.data);
  activeEventSource.addEventListener("done", async () => {
    activeEventSource.close();
    activeEventSource = null;
    btn.disabled = false;
    btn.className = "btn btn-primary";
    btn.textContent = "▶ RUN";
    const finalRun = await apiFetch(`/runs/${run.id}`);
    if (activeScenario.type === "suite") {
      const children = allScenarios.filter((c) => c.suite_id === activeScenario.id);
      const map = Object.fromEntries((finalRun.results || []).map((r) => [r.scenario_id, r.status]));
      renderSuiteSidebar(children, map);
    }
  });
}

async function loadHistory() {
  const runs = await apiFetch("/runs");
  const list = document.getElementById("history-sidebar");
  list.innerHTML = "";
  for (const r of runs) {
    const dotCls = r.status === "pass" ? "dot-pass" : r.status === "fail" || r.status === "error" ? "dot-fail" : "dot-warn";
    const item = document.createElement("div");
    item.className = "history-item";
    item.innerHTML = `
      <span><span class="dot ${dotCls}"></span> <span class="mono">${r.id.slice(0, 8)}</span> · ${r.env}</span>
      <span class="pill ${r.status === "pass" ? "pill-pass" : "pill-fail"}">${r.status}</span>
    `;
    item.onclick = () => showHistoryDetail(r);
    list.appendChild(item);
  }
}

async function showHistoryDetail(run) {
  lastRunId = run.id;
  const detail = document.getElementById("history-detail");
  const evidence = await apiFetch(`/runs/${run.id}/evidence`);
  const video = evidence.find((e) => e.kind === "video");
  const images = evidence.filter((e) => e.kind === "val_screenshot" || e.kind === "screenshot");

  detail.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center">
      <strong class="mono">Run ${run.id}</strong>
      <a href="/runs/${run.id}/report" target="_blank" class="btn">Standalone HTML Report</a>
    </div>
    ${video
      ? `<video class="ev-video" controls src="/evidence/${video.id}/stream"></video>`
      : `<div class="pop muted">No video recorded for this run.</div>`}
    <div class="evidence-grid" id="ev-gallery"></div>
  `;

  const gallery = detail.querySelector("#ev-gallery");
  for (const img of images) {
    const card = document.createElement("div");
    card.className = "ev-card";
    const badge = img.kind === "val_screenshot" ? `<span class="pill pill-pass">VALIDASI</span>` : `<span class="pill pill-muted">FAILURE</span>`;
    card.innerHTML = `${badge}<img src="/evidence/${img.id}/stream" alt="${img.label || ""}" /><span class="mono muted">${img.label || ""}</span>`;
    card.querySelector("img").onclick = () => {
      document.getElementById("lightbox-caption").textContent = img.label || img.kind;
      document.getElementById("lightbox-img").src = `/evidence/${img.id}/stream`;
      document.getElementById("lightbox-modal").classList.remove("hidden");
    };
    gallery.appendChild(card);
  }
}

function openAckModal() {
  if (!lastRunId) {
    alert("Run or select a history run first.");
    return;
  }
  document.getElementById("ack-iframe").src = `/runs/${lastRunId}/report`;
  document.getElementById("ack-modal").classList.remove("hidden");
}
