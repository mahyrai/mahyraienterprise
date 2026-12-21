import { apiFetch } from "./api.js";
import { initRunnerHandlers, selectRunnerTarget, setRunnerScenarios } from "./runner.js";
import { initScenarioHandlers, loadModulesAndScenarios } from "./scenarios.js";

function initTheme() {
  const saved = localStorage.getItem("mahyrai-theme") || "light";
  const btn = document.getElementById("btn-theme-toggle");
  const apply = (theme) => {
    if (theme === "dark") document.documentElement.setAttribute("data-theme", "dark");
    else document.documentElement.removeAttribute("data-theme");
    btn.textContent = theme === "dark" ? "☀ Light" : "🌙 Dark";
    localStorage.setItem("mahyrai-theme", theme);
  };
  apply(saved);
  btn.onclick = () => {
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    apply(isDark ? "light" : "dark");
  };
}

function switchView(viewName) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.querySelectorAll(".view").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${viewName}`);
  });
}

function openInRunner(scenario) {
  switchView("runner");
  if (scenario) selectRunnerTarget(scenario);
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

initTheme();
initScenarioHandlers(openInRunner);
initRunnerHandlers();
checkHealth();
loadModulesAndScenarios(openInRunner).then(setRunnerScenarios);
