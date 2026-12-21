import { apiFetch, getWorkspace } from "./api.js";
import { initTheme } from "./theme.js";

let allScenarios = [];
let devices = [];
let selectedDeviceId = null;
let activeScenario = null;
let lastRunId = null;
let activeEventSource = null;

initTheme();

async function init() {
  [allScenarios, devices] = await Promise.all([
    apiFetch("/api/scenarios"),
    apiFetch("/api/devices"),
  ]);

  renderDeviceMenu();

  const params = new URLSearchParams(location.search);
  const focusCode = params.get("focus");
  const reqId = params.get("scenario_id");
  const target =
    allScenarios.find((s) => (focusCode && s.code === focusCode) || (reqId && s.id === reqId)) ||
    allScenarios[0];
  if (target) {
    await selectTarget(target);
  }
}

function renderDeviceMenu() {
  const menu = document.getElementById("devMenu");
  menu.innerHTML = "";
  for (const d of devices) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `dev-pick-item ${d.id === selectedDeviceId ? "active" : ""}`;
    btn.innerHTML = `
      <span class="dev-pick-meta">
        <span class="dev-pick-model">${d.name}</span>
        <span class="dev-pick-serial">${d.identifier}</span>
      </span>
      ${d.id === selectedDeviceId ? `<span class="dev-pick-chk">✓</span>` : ""}
    `;
    btn.onclick = () => {
      selectedDeviceId = d.id;
      document.getElementById("devPickLabel").textContent = d.name;
      menu.classList.remove("open");
      renderDeviceMenu();
    };
    menu.appendChild(btn);
  }
}

async function selectTarget(sc) {
  activeScenario = sc;
  const children = sc.type === "suite" ? allScenarios.filter((c) => c.suite_id === sc.id) : [];
  document.getElementById("runnerTargetCode").textContent =
    sc.type === "suite" ? `${sc.code} · ${children.length} TEST CASES` : `${sc.code} · ${sc.target_type.toUpperCase()}`;
  document.getElementById("runnerTargetTitle").textContent = sc.title;

  const matchingDev = devices.find((d) =>
    sc.target_type === "api" ? d.provider === "api" : d.provider === "web_headless"
  ) || devices[0];
  if (matchingDev) {
    selectedDeviceId = matchingDev.id;
    document.getElementById("devPickLabel").textContent = matchingDev.name;
    renderDeviceMenu();
  }

  const tagsEl = document.getElementById("runnerTargetTags");
  tagsEl.innerHTML = sc.ever_passed
    ? `<span class="badge g">Ever Passed</span>`
    : `<span class="badge a">${sc.status}</span>`;

  // Collect editable vars (for suites, aggregate unique non-checkbox child vars)
  const rawVars = sc.type === "suite"
    ? children.flatMap((c) => c.vars || [])
    : (sc.vars || []);
  const seenKeys = new Set();
  const editableVars = rawVars.filter((v) => {
    if (v.field_type === "checkbox" || seenKeys.has(v.key)) return false;
    seenKeys.add(v.key);
    return true;
  });

  const dataSection = document.getElementById("dataSection");
  const fieldsEl = document.getElementById("dataFields");
  fieldsEl.innerHTML = "";
  if (!editableVars.length) {
    dataSection.style.display = "none";
  } else {
    dataSection.style.display = "";
    for (const v of editableVars) {
      const lbl = document.createElement("label");
      lbl.innerHTML = `<span class="df-lbl">${v.key}</span><span class="df-wrap"><input data-var="${v.key}" value="${v.value || ""}" /></span>`;
      fieldsEl.appendChild(lbl);
    }
  }

  const split = document.getElementById("suiteSplit");
  if (sc.type === "suite") {
    split.classList.add("is-suite");
    document.getElementById("suiteCount").textContent = String(children.length);
    renderSuiteList(children, {});
  } else {
    split.classList.remove("is-suite");
  }

  // Auto-reattach if an active run exists on browser refresh
  const runs = await apiFetch(`/api/runs?tests=${encodeURIComponent(sc.code)}`);
  if (runs.length) {
    lastRunId = runs[0].id;
    if (runs[0].status === "running" || runs[0].status === "queued") {
      attachToRunStream(runs[0].id);
    }
  }
}

function renderSuiteList(children, statusMap) {
  const list = document.getElementById("suiteTcList");
  list.innerHTML = "";
  for (const tc of children) {
    const st = statusMap[tc.id] || "pending";
    const cls = st === "pass" ? "passed" : st === "fail" || st === "error" ? "failed" : st === "running" ? "running" : "";
    const ico = st === "pass" ? "✓" : st === "fail" || st === "error" ? "✕" : st === "running" ? "▶" : "○";
    const item = document.createElement("div");
    item.className = `suite-tc-item ${cls}`;
    item.innerHTML = `
      <span class="suite-tc-ico">${ico}</span>
      <div class="suite-tc-main">
        <div class="suite-tc-fn">${tc.code}</div>
        <div class="suite-tc-meta">${tc.title}</div>
      </div>
      <span class="suite-tc-arrow">▸</span>
    `;
    item.onclick = () => openTcDrawer(tc);
    list.appendChild(item);
  }
}

function openTcDrawer(tc) {
  document.getElementById("drawerTitle").textContent = `${tc.code} · ${tc.title}`;
  const stepsHtml = (tc.steps || []).map((s) => `<li><span class="mono">${s.keyword}</span> ${s.target || ""}</li>`).join("");
  const varsHtml = (tc.vars || []).map((v) => `<span class="std-k">${v.key}</span><span class="std-v">${v.value || ""}</span>`).join("");
  document.getElementById("drawerBody").innerHTML = `
    <div class="std-grid">
      <div class="std-col"><h4>Steps</h4><div class="std-pop"><ol class="std-poplist">${stepsHtml || "<li class='dim'>No steps</li>"}</ol></div></div>
      <div class="std-col"><h4>Test Data</h4><div class="std-pop"><div class="std-kv">${varsHtml || "<span class='dim'>None</span>"}</div></div></div>
      <div class="std-col"><h4>Expected Result</h4><div class="std-pop"><ol class="std-poplist"><li>${tc.expected_result || "—"}</li></ol></div></div>
    </div>
  `;
  document.getElementById("suiteTcDrawer").classList.add("open");
}

function appendLog(line) {
  if (line.includes("[TC_STATUS] ")) {
    const idx = line.indexOf("[TC_STATUS] ");
    const parts = line.slice(idx + 12).trim().split(" ");
    const [tcId, st] = parts;
    if (activeScenario && activeScenario.type === "suite") {
      const children = allScenarios.filter((c) => c.suite_id === activeScenario.id);
      window.__suiteStatusMap = window.__suiteStatusMap || {};
      window.__suiteStatusMap[tcId] = st;
      renderSuiteList(children, window.__suiteStatusMap);
    }
    return;
  }
  const pre = document.getElementById("consoleLog");
  const span = document.createElement("span");
  if (line.includes("passed") || line.includes("PASS")) span.className = "pass";
  else if (line.includes("failed") || line.includes("error") || line.includes("FAIL")) span.className = "fail";
  else span.className = "dim";
  span.textContent = line + "\n";
  pre.appendChild(span);
  pre.scrollTop = pre.scrollHeight;
}

function attachToRunStream(runId) {
  const btn = document.getElementById("btnRun");
  btn.disabled = true;
  btn.classList.add("running");
  document.getElementById("btnRunLabel").textContent = "RUNNING";
  document.getElementById("runnerStatusText").textContent = "RUNNING…";
  document.getElementById("consoleLog").innerHTML = "";
  window.__suiteStatusMap = {};

  if (activeEventSource) activeEventSource.close();
  activeEventSource = new EventSource(`/api/runs/${runId}/stream?ws=${encodeURIComponent(getWorkspace())}`);
  activeEventSource.onmessage = (ev) => appendLog(ev.data);
  activeEventSource.addEventListener("done", async () => {
    activeEventSource.close();
    activeEventSource = null;
    btn.disabled = false;
    btn.classList.remove("running");
    document.getElementById("btnRunLabel").textContent = "▶ RUN";
    const finalRun = await apiFetch(`/api/runs/${runId}`);
    document.getElementById("runnerStatusText").textContent = finalRun.status.toUpperCase();
    if (activeScenario && activeScenario.type === "suite") {
      const children = allScenarios.filter((c) => c.suite_id === activeScenario.id);
      const map = Object.fromEntries((finalRun.results || []).map((r) => [r.scenario_id, r.status]));
      renderSuiteList(children, map);
    }
  });
}

document.getElementById("btnCloseDrawer").onclick = () => document.getElementById("suiteTcDrawer").classList.remove("open");
document.getElementById("devPickBtn").onclick = (e) => {
  e.stopPropagation();
  document.getElementById("devMenu").classList.toggle("open");
};
document.addEventListener("click", () => document.getElementById("devMenu").classList.remove("open"));

document.getElementById("btnReconnectDev").onclick = async () => {
  const dot = document.getElementById("devDot");
  dot.className = "dev-dot checking";
  devices = await apiFetch("/api/devices/reconnect", { method: "POST" });
  dot.className = "dev-dot on";
  renderDeviceMenu();
};

document.getElementById("btnTroubleshoot").onclick = async () => {
  const side = document.getElementById("runnerAiSide");
  side.classList.toggle("on");
  if (side.classList.contains("on") && lastRunId) {
    const ctx = await apiFetch("/api/ai/run-context", {
      method: "POST",
      body: JSON.stringify({ run_id: lastRunId }),
    });
    side.querySelector(".ai-side-chat").innerHTML = `
      <div class="ai-msg u">Troubleshoot ${ctx.scenario_code} (${ctx.status})</div>
      <div class="ai-msg a">Error: ${ctx.error_message || "No error recorded"}\n\nLog tail:\n${ctx.log_tail || "—"}</div>
    `;
  }
};
document.getElementById("btnCloseAiSide").onclick = () => document.getElementById("runnerAiSide").classList.remove("on");
document.getElementById("hrToggle").onclick = () => document.getElementById("historyReport").classList.toggle("min");
document.getElementById("imgLightbox").onclick = () => document.getElementById("imgLightbox").classList.remove("show");
document.getElementById("btnCloseAck").onclick = () => document.getElementById("ackBackdrop").classList.remove("open");
document.getElementById("btnCopyAck").onclick = () => {
  if (lastRunId) navigator.clipboard?.writeText(`${location.origin}/api/runs/${lastRunId}/report`);
};
document.getElementById("btnSendAck").onclick = async () => {
  if (!lastRunId) return;
  await apiFetch(`/api/runs/${lastRunId}/ack`, { method: "POST", body: JSON.stringify({ recipients: [] }) });
  document.getElementById("ackBackdrop").classList.remove("open");
};
document.getElementById("btnShare").onclick = () => {
  navigator.clipboard?.writeText(location.href);
  document.getElementById("btnShare").classList.add("copied");
};
document.getElementById("btnAck").onclick = () => {
  if (!lastRunId) return;
  document.getElementById("ackIframe").src = `/api/runs/${lastRunId}/report`;
  document.getElementById("ackBackdrop").classList.add("open");
};

document.getElementById("tabConsole").onclick = () => switchPane("console");
document.getElementById("tabHistory").onclick = () => { switchPane("history"); loadHistory(); };

function switchPane(pane) {
  const isHist = pane === "history";
  document.getElementById("tabConsole").classList.toggle("active", !isHist);
  document.getElementById("tabHistory").classList.toggle("active", isHist);
  document.getElementById("suiteSplit").style.display = isHist ? "none" : "flex";
  document.getElementById("historyPane").classList.toggle("on", isHist);
  document.getElementById("historyReport").style.display = isHist ? "flex" : "none";
}

document.getElementById("btnRun").onclick = async () => {
  if (!activeScenario) return;
  const varsOverride = {};
  document.querySelectorAll("#dataFields input[data-var]").forEach((inp) => {
    varsOverride[inp.dataset.var] = inp.value;
  });

  const run = await apiFetch("/api/runs", {
    method: "POST",
    body: JSON.stringify({
      scenario_id: activeScenario.id,
      env: "dev",
      device_id: selectedDeviceId,
      vars_override: varsOverride,
    }),
  });
  lastRunId = run.id;
  attachToRunStream(run.id);
};

async function loadHistory() {
  const query = activeScenario ? `?tests=${encodeURIComponent(activeScenario.code)}` : "";
  const runs = await apiFetch(`/api/runs${query}`);
  const list = document.getElementById("historyList");
  list.innerHTML = "";
  if (!runs.length) {
    list.innerHTML = `<div class="hi-empty">No runs recorded yet. Click ▶ RUN to start.</div>`;
    return;
  }
  runs.forEach((r, idx) => {
    const hd = r.status === "pass" ? "ok" : r.status === "running" ? "run" : "bad";
    const hb = r.status === "pass" ? "passed" : r.status === "running" ? "running" : "failed";
    const row = document.createElement("div");
    row.className = `hi ${idx === 0 ? "sel" : ""}`;
    row.innerHTML = `<span class="hd ${hd}"></span><span class="hid">${r.id.slice(0, 12)}</span><span class="hb ${hb}">${r.status}</span>`;
    row.onclick = () => {
      list.querySelectorAll(".hi").forEach((el) => el.classList.remove("sel"));
      row.classList.add("sel");
      showHistoryDetail(r);
    };
    list.appendChild(row);
  });
  await showHistoryDetail(runs[0]);
}

function renderFormattedLog(lines) {
  const logEl = document.getElementById("historyLog");
  logEl.innerHTML = "";
  for (const line of lines) {
    if (line.includes("[TC_STATUS] ")) continue;
    const div = document.createElement("div");
    if (line.includes("[validasi]")) {
      div.className = "rl-val";
      div.textContent = line;
    } else if (line.includes("[TC]") && line.includes("passed")) {
      div.className = "rl-banner ok";
      div.textContent = line;
    } else if (line.includes("[TC]") && (line.includes("failed") || line.includes("error"))) {
      div.className = "rl-banner bad";
      div.textContent = line;
    } else {
      div.className = "rl-row rl-step";
      div.textContent = line;
    }
    logEl.appendChild(div);
  }
}

async function showHistoryDetail(run) {
  lastRunId = run.id;
  document.getElementById("historyMeta").innerHTML = `<span>Run ${run.id} · ${run.env}</span><span>${run.status.toUpperCase()}</span>`;

  const [evidence, logData] = await Promise.all([
    apiFetch(`/api/runs/${run.id}/evidence`),
    apiFetch(`/api/runs/${run.id}/log`),
  ]);
  renderFormattedLog(logData.lines || []);

  const video = evidence.find((e) => e.kind === "video");
  const images = evidence.filter((e) => e.kind === "val_screenshot" || e.kind === "screenshot");
  document.getElementById("hrBadge").textContent = `${video ? 1 : 0} video · ${images.length} shots`;

  const body = document.getElementById("hrBody");
  body.innerHTML = `
    <div class="hr-label">Recording (H.264 · yuv420p)</div>
    ${video
      ? `<video controls src="/api/evidence/${video.id}/stream"></video>`
      : `<div class="hr-novid"><div class="hr-novid-t">No Video Recorded</div><div class="hr-novid-s">Video evidence streams here via GET/HEAD + HTTP Range (206).</div></div>`}
    <div class="hr-label">Validation Screenshots</div>
    <div class="gallery" id="hrGallery"></div>
    <a class="hr-open" href="/api/runs/${run.id}/report" target="_blank">Open Standalone HTML Report ↗</a>
  `;
  const gal = body.querySelector("#hrGallery");
  for (const img of images) {
    const a = document.createElement("a");
    a.href = "#";
    if (img.kind === "val_screenshot") a.className = "is-val";
    a.innerHTML = `${img.kind === "val_screenshot" ? `<span class="val-tag">VALIDASI</span>` : ""}<img src="/api/evidence/${img.id}/stream" alt="" /><span class="val-cap">${img.label || ""}</span>`;
    a.onclick = (e) => {
      e.preventDefault();
      document.getElementById("lightboxImg").src = `/api/evidence/${img.id}/stream`;
      document.getElementById("imgLightbox").classList.add("show");
    };
    gal.appendChild(a);
  }
}

init();
