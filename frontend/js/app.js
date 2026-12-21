import { apiFetch } from "./api.js";
import { initRunnerHandlers } from "./runner.js";
import { initScenarioHandlers, loadModulesAndScenarios } from "./scenarios.js";

function switchView(viewName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.querySelectorAll(".view").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${viewName}`);
  });
}

function openInRunner(scenarioId) {
  switchView("runner");
  const sel = document.getElementById("runner-scenario-select");
  if (scenarioId) sel.value = scenarioId;
}

async function checkHealth() {
  const pill = document.getElementById("health-pill");
  try {
    const data = await apiFetch("/health");
    pill.textContent = `healthy (${data.database})`;
    pill.className = "pill pill-pass";
  } catch {
    pill.textContent = "offline";
    pill.className = "pill pill-fail";
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.onclick = () => switchView(btn.dataset.view);
});

initScenarioHandlers(openInRunner);
initRunnerHandlers();
checkHealth();
loadModulesAndScenarios(openInRunner);
