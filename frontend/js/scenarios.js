import { apiFetch } from "./api.js";

let activeModuleId = "";
let selectedScenario = null;

export async function loadModulesAndScenarios(onOpenRunner) {
  const modules = await apiFetch("/modules");
  const tabsEl = document.getElementById("module-tabs");
  tabsEl.innerHTML = "";

  const allBtn = document.createElement("button");
  allBtn.className = `btn ${activeModuleId === "" ? "btn-primary" : "btn-secondary"}`;
  allBtn.textContent = "All Modules";
  allBtn.onclick = () => { activeModuleId = ""; loadModulesAndScenarios(onOpenRunner); };
  tabsEl.appendChild(allBtn);

  for (const mod of modules) {
    const btn = document.createElement("button");
    btn.className = `btn ${activeModuleId === mod.id ? "btn-primary" : "btn-secondary"}`;
    btn.textContent = mod.name;
    btn.onclick = () => { activeModuleId = mod.id; loadModulesAndScenarios(onOpenRunner); };
    tabsEl.appendChild(btn);
  }

  const params = new URLSearchParams();
  if (activeModuleId) params.set("module_id", activeModuleId);
  const statusVal = document.getElementById("status-filter").value;
  if (statusVal) params.set("status", statusVal);
  const searchVal = document.getElementById("search-input").value.trim();
  if (searchVal) params.set("search", searchVal);

  const scenarios = await apiFetch(`/scenarios?${params.toString()}`);
  renderScenariosTable(scenarios, onOpenRunner);
  populateRunnerSelect(scenarios);
}

function renderScenariosTable(scenarios, onOpenRunner) {
  const tbody = document.getElementById("scenarios-tbody");
  tbody.innerHTML = "";
  for (const sc of scenarios) {
    const tr = document.createElement("tr");
    const trustPill = sc.ever_passed
      ? `<span class="pill pill-pass">ever_passed</span>`
      : `<span class="pill pill-muted">unverified</span>`;
    const statusClass = sc.status === "draft" ? "pill-draft" : sc.status === "active" ? "pill-pass" : "pill-muted";

    tr.innerHTML = `
      <td><strong>${sc.code}</strong></td>
      <td>${sc.title}</td>
      <td>${sc.type}</td>
      <td>${sc.target_type}</td>
      <td><span class="pill ${statusClass}">${sc.status}</span></td>
      <td>${trustPill}</td>
      <td>
        <button class="btn btn-secondary btn-inspect">Inspect</button>
        <button class="btn btn-primary btn-run-nav">Runner</button>
      </td>
    `;
    tr.querySelector(".btn-inspect").onclick = () => openDrawer(sc, onOpenRunner);
    tr.querySelector(".btn-run-nav").onclick = () => onOpenRunner(sc.id);
    tbody.appendChild(tr);
  }
}

function populateRunnerSelect(scenarios) {
  const sel = document.getElementById("runner-scenario-select");
  const prev = sel.value;
  sel.innerHTML = "";
  for (const sc of scenarios) {
    const opt = document.createElement("option");
    opt.value = sc.id;
    opt.textContent = `${sc.code} — ${sc.title} (${sc.target_type})`;
    sel.appendChild(opt);
  }
  if (prev) sel.value = prev;
}

function openDrawer(sc, onOpenRunner) {
  selectedScenario = sc;
  document.getElementById("scenario-drawer").classList.remove("hidden");
  document.getElementById("drawer-title").textContent = `${sc.code} — ${sc.title} [${sc.status}]`;
  document.getElementById("edit-steps").value = JSON.stringify(sc.steps || [], null, 2);
  document.getElementById("edit-vars").value = JSON.stringify(sc.vars || [], null, 2);
  document.getElementById("edit-expected").value = sc.expected_result || "";
  document.getElementById("btn-open-runner").onclick = () => onOpenRunner(sc.id);
}

export function initScenarioHandlers(onOpenRunner) {
  document.getElementById("search-input").oninput = () => loadModulesAndScenarios(onOpenRunner);
  document.getElementById("status-filter").onchange = () => loadModulesAndScenarios(onOpenRunner);
  document.getElementById("btn-close-drawer").onclick = () => {
    document.getElementById("scenario-drawer").classList.add("hidden");
  };

  document.getElementById("btn-new-module").onclick = async () => {
    const name = prompt("Module name (e.g. Checkout):");
    if (!name) return;
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
    await apiFetch("/modules", { method: "POST", body: JSON.stringify({ name, slug }) });
    await loadModulesAndScenarios(onOpenRunner);
  };

  document.getElementById("btn-new-scenario").onclick = async () => {
    const modules = await apiFetch("/modules");
    if (!modules.length) {
      alert("Create a Module first.");
      return;
    }
    const modId = activeModuleId || modules[0].id;
    const code = prompt("Scenario code (e.g. TC-001):");
    const title = prompt("Scenario title:");
    if (!code || !title) return;
    await apiFetch("/scenarios", {
      method: "POST",
      body: JSON.stringify({ module_id: modId, code, title, target_type: "api", status: "draft" }),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };

  document.getElementById("btn-approve-tc").onclick = async () => {
    if (!selectedScenario) return;
    await apiFetch(`/scenarios/${selectedScenario.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "active" }),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };

  document.getElementById("btn-save-steps").onclick = async () => {
    if (!selectedScenario) return;
    const steps = JSON.parse(document.getElementById("edit-steps").value || "[]");
    await apiFetch(`/scenarios/${selectedScenario.id}/steps`, {
      method: "PUT",
      body: JSON.stringify(steps),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };

  document.getElementById("btn-save-vars").onclick = async () => {
    if (!selectedScenario) return;
    const vars = JSON.parse(document.getElementById("edit-vars").value || "[]");
    await apiFetch(`/scenarios/${selectedScenario.id}/vars`, {
      method: "PUT",
      body: JSON.stringify(vars),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };

  document.getElementById("btn-save-expected").onclick = async () => {
    if (!selectedScenario) return;
    const expected_result = document.getElementById("edit-expected").value;
    await apiFetch(`/scenarios/${selectedScenario.id}`, {
      method: "PATCH",
      body: JSON.stringify({ expected_result }),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };
}
