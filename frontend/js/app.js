import { initAIWorkspace } from "./ai.js";
import { apiFetch } from "./api.js";
import { initConfigTab } from "./config.js";
import { loadScenarios } from "./scenarios.js";
import { initTheme } from "./theme.js";

let activeTab = "module";
let activeModuleId = "";

async function renderNavAndModules() {
  const modules = await apiFetch("/api/scenarios/modules");
  const nav = document.getElementById("navTabs");
  nav.innerHTML = "";

  const addTab = (label, tabName, modId = "") => {
    const btn = document.createElement("button");
    btn.textContent = label;
    const isActive = activeTab === tabName && (tabName !== "module" || activeModuleId === modId);
    if (isActive) btn.classList.add("active");
    btn.onclick = () => {
      activeTab = tabName;
      activeModuleId = modId;
      document.querySelectorAll("#navTabs button").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      document.getElementById(`tab-${tabName}`).classList.add("active");
      document.body.className = `tab-${tabName}-active`;
      if (tabName === "module") loadScenarios(activeModuleId);
      if (tabName === "config") initConfigTab();
    };
    nav.appendChild(btn);
  };

  if (!modules.length) addTab("Scenarios", "module", "");
  else modules.forEach((m, i) => {
    if (i === 0 && activeModuleId === "") activeModuleId = m.id;
    addTab(m.name, "module", m.id);
  });
  addTab("AI", "ai");
  addTab("Config", "config");
}

async function checkHealth() {
  const el = document.getElementById("sc-health");
  try {
    const data = await apiFetch("/api/health");
    el.textContent = `Ready · DB ${data.database}`;
  } catch {
    el.textContent = "Offline";
  }
}

initTheme();
document.getElementById("modSearchBtn").onclick = () => {
  document.getElementById("modSearchWrap").classList.toggle("open");
  document.getElementById("modSearch").focus();
};
document.getElementById("modSearch").oninput = () => loadScenarios(activeModuleId);

const toggleAiSide = () => document.getElementById("aiGrid").classList.toggle("side-hidden");
document.getElementById("aiSideToggle").onclick = toggleAiSide;
document.getElementById("aiSideToggleChat").onclick = toggleAiSide;

document.getElementById("btnNewModule").onclick = async () => {
  const name = prompt("Module name (e.g. Web App):");
  if (!name) return;
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  const mod = await apiFetch("/api/modules", { method: "POST", body: JSON.stringify({ name, slug }) });
  activeModuleId = mod.id;
  await renderNavAndModules();
  await loadScenarios(activeModuleId);
};

document.getElementById("btnNewScenario").onclick = async () => {
  const modules = await apiFetch("/api/scenarios/modules");
  if (!modules.length) {
    alert("Create a Module first.");
    return;
  }
  const modId = activeModuleId || modules[0].id;
  const code = prompt("Scenario code (e.g. TC-001):");
  const title = prompt("Scenario title:");
  if (!code || !title) return;
  await apiFetch("/api/scenarios", {
    method: "POST",
    body: JSON.stringify({ module_id: modId, code, title, target_type: "api", status: "draft" }),
  });
  await loadScenarios(activeModuleId);
};

checkHealth();
renderNavAndModules().then(() => loadScenarios(activeModuleId));
initAIWorkspace(() => loadScenarios(activeModuleId));
