import { apiFetch } from "./api.js";

let activeModuleId = "";
const expandedIds = new Set();
let saveTimer = null;

export async function loadModulesAndScenarios(onOpenRunner) {
  const modules = await apiFetch("/modules");
  const tabsEl = document.getElementById("module-tabs");
  tabsEl.innerHTML = "";

  const makeTab = (id, label) => {
    const btn = document.createElement("button");
    btn.className = `btn btn-icon ${activeModuleId === id ? "btn-primary" : ""}`;
    btn.textContent = label;
    btn.onclick = () => { activeModuleId = id; loadModulesAndScenarios(onOpenRunner); };
    return btn;
  };
  tabsEl.appendChild(makeTab("", "All Modules"));
  for (const mod of modules) tabsEl.appendChild(makeTab(mod.id, mod.name));

  const params = new URLSearchParams();
  if (activeModuleId) params.set("module_id", activeModuleId);
  const statusVal = document.getElementById("status-filter").value;
  if (statusVal) params.set("status", statusVal);
  const priorityVal = document.getElementById("priority-filter").value;
  if (priorityVal) params.set("priority", priorityVal);
  const searchVal = document.getElementById("search-input").value.trim();
  if (searchVal) params.set("search", searchVal);

  const scenarios = await apiFetch(`/scenarios?${params.toString()}`);
  renderScenariosTable(scenarios, onOpenRunner);
  return scenarios;
}

function renderScenariosTable(scenarios, onOpenRunner) {
  const tbody = document.getElementById("scenarios-tbody");
  tbody.innerHTML = "";

  const suites = scenarios.filter((s) => s.type === "suite");
  const tcs = scenarios.filter((s) => s.type !== "suite");

  document.getElementById("count-total").textContent = String(tcs.length);
  document.getElementById("count-passed").textContent = String(tcs.filter((s) => s.ever_passed).length);

  let idx = 0;
  const appendGroup = (label, items) => {
    if (!items.length) return;
    const grp = document.createElement("tr");
    grp.className = "group-row";
    grp.innerHTML = `<td colspan="4">${label} (${items.length})</td>`;
    tbody.appendChild(grp);

    for (const sc of items) {
      idx += 1;
      const isExpanded = expandedIds.has(sc.id);
      const dotClass = sc.ever_passed ? "dot-pass" : sc.status === "draft" ? "dot-warn" : "";
      const typeBadge = sc.type === "suite" ? `<span class="pill pill-warn">SUITE</span>` : "";
      const statusBadge = `<span class="pill ${sc.status === "active" ? "pill-pass" : sc.status === "draft" ? "pill-warn" : "pill-muted"}">${sc.status}</span>`;

      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><button class="btn btn-icon btn-expand">${isExpanded ? "▾" : "▸"}</button></td>
        <td class="mono muted">${idx}</td>
        <td>
          <div class="tc-title-upper">${sc.title}</div>
          <div class="tc-sub">
            <span class="dot ${dotClass}"></span>
            <span class="mono muted">${sc.code}</span>
            ${typeBadge}
            ${statusBadge}
            <span class="pill pill-muted">${sc.target_type}</span>
          </div>
        </td>
        <td>
          <button class="btn btn-primary btn-icon btn-run-nav" title="Open in Runner">▶</button>
          ${sc.status === "draft" ? `<button class="btn btn-icon btn-approve" title="Approve Draft">✓</button>` : ""}
        </td>
      `;

      tr.querySelector(".btn-expand").onclick = () => {
        if (expandedIds.has(sc.id)) expandedIds.delete(sc.id);
        else expandedIds.add(sc.id);
        renderScenariosTable(scenarios, onOpenRunner);
      };
      tr.querySelector(".btn-run-nav").onclick = () => onOpenRunner(sc);
      const approveBtn = tr.querySelector(".btn-approve");
      if (approveBtn) {
        approveBtn.onclick = async () => {
          await apiFetch(`/scenarios/${sc.id}`, { method: "PATCH", body: JSON.stringify({ status: "active" }) });
          await loadModulesAndScenarios(onOpenRunner);
        };
      }
      tbody.appendChild(tr);

      if (isExpanded) {
        const expRow = document.createElement("tr");
        expRow.className = "expand-row";
        const cell = document.createElement("td");
        cell.colSpan = 4;
        cell.appendChild(buildPopGrid(sc));
        expRow.appendChild(cell);
        tbody.appendChild(expRow);
      }
    }
  };

  appendGroup("Test Suites", suites);
  appendGroup("Test Cases", tcs);
}

export function buildPopGrid(sc) {
  const grid = document.createElement("div");
  grid.className = "pop-grid";

  // 1. Steps
  const stepsCard = document.createElement("div");
  stepsCard.className = "pop";
  const stepsList = (sc.steps || [])
    .map((s) => `<li><span class="mono">${s.keyword}</span> ${s.target || ""} ${s.value ? `→ <span class="mono">${s.value}</span>` : ""}</li>`)
    .join("");
  stepsCard.innerHTML = `<h4>Steps</h4><ol>${stepsList || "<li class='muted'>No steps defined</li>"}</ol>`;

  // 2. Test Data (debounced autosave)
  const varsCard = document.createElement("div");
  varsCard.className = "pop";
  varsCard.innerHTML = `<h4>Test Data</h4>`;
  const vars = sc.vars || [];
  if (!vars.length) {
    varsCard.innerHTML += `<div class="muted" style="font-size:12.5px">No variables defined</div>`;
  } else {
    for (const v of vars) {
      const row = document.createElement("div");
      row.className = "var-row";
      row.innerHTML = `<span class="mono muted">${v.key} (${v.env})</span>`;
      const input = document.createElement("input");
      input.type = v.field_type === "checkbox" ? "checkbox" : "text";
      if (v.field_type === "checkbox") input.checked = v.value === "true";
      else input.value = v.value || "";

      input.oninput = () => {
        v.value = v.field_type === "checkbox" ? String(input.checked) : input.value;
        clearTimeout(saveTimer);
        saveTimer = setTimeout(() => {
          apiFetch(`/scenarios/${sc.id}/vars`, {
            method: "PUT",
            body: JSON.stringify(vars.map(({ env, key, value, field_type, options_json }) => ({
              env, key, value, field_type, options_json,
            }))),
          });
        }, 450);
      };
      row.appendChild(input);
      varsCard.appendChild(row);
    }
  }

  // 3. Expected Result
  const expCard = document.createElement("div");
  expCard.className = "pop";
  expCard.innerHTML = `<h4>Expected Result</h4><div style="font-size:13px;white-space:pre-wrap">${sc.expected_result || "—"}</div>`;

  grid.appendChild(stepsCard);
  grid.appendChild(varsCard);
  grid.appendChild(expCard);
  return grid;
}

export function initScenarioHandlers(onOpenRunner) {
  document.getElementById("search-input").oninput = () => loadModulesAndScenarios(onOpenRunner);
  document.getElementById("status-filter").onchange = () => loadModulesAndScenarios(onOpenRunner);
  document.getElementById("priority-filter").onchange = () => loadModulesAndScenarios(onOpenRunner);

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
    const code = prompt("Scenario code (e.g. TC-001):");
    const title = prompt("Scenario title:");
    if (!code || !title) return;
    await apiFetch("/scenarios", {
      method: "POST",
      body: JSON.stringify({ module_id: modules[0].id, code, title, target_type: "api", status: "draft" }),
    });
    await loadModulesAndScenarios(onOpenRunner);
  };
}
