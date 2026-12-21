import { apiFetch, getWorkspace } from "./api.js";

let activeSessionId = null;
let selectedModel = localStorage.getItem("mahyrai-ai-model") || "fast-default";
let selectedEffort = localStorage.getItem("mahyrai-ai-effort") || "low";
let modelsCache = [];
let pendingAttachments = [];
let pendingRunId = null;
let abortCtrl = null;

export async function initAIWorkspace(onDraftCreated) {
  await loadModels();
  await loadSessions();

  document.getElementById("aiNewSession").onclick = async () => {
    const s = await apiFetch("/api/ai/sessions", {
      method: "POST",
      body: JSON.stringify({ model: selectedModel, reasoning_effort: selectedEffort }),
    });
    activeSessionId = s.id;
    await loadSessions();
    renderChat(s);
  };

  document.getElementById("aiAttachBtn").onclick = () => document.getElementById("aiFileInput").click();
  document.getElementById("aiFileInput").onchange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    const resp = await fetch("/api/ai/media", {
      method: "POST",
      headers: { "X-Workspace": getWorkspace() },
      body: fd,
    });
    if (resp.ok) {
      pendingAttachments.push(await resp.json());
      renderMediaBar();
    }
    e.target.value = "";
  };

  document.getElementById("aiInjectRunBtn").onclick = async () => {
    const runs = await apiFetch("/api/runs");
    const failed = runs.find((r) => r.status === "fail" || r.status === "error") || runs[0];
    if (!failed) return;
    const ctx = await apiFetch("/api/ai/run-context", {
      method: "POST",
      body: JSON.stringify({ run_id: failed.id }),
    });
    pendingRunId = failed.id;
    const promptEl = document.getElementById("aiPrompt");
    promptEl.value = `Diagnose failed run ${ctx.scenario_code} (${ctx.status}): ${ctx.error_message || "see logs"}`;
    promptEl.focus();
  };

  document.getElementById("aiModelBtn").onclick = (e) => {
    e.stopPropagation();
    document.getElementById("aiModelPop").classList.toggle("hidden");
  };
  document.getElementById("aiModelPop").onclick = (e) => e.stopPropagation();
  document.addEventListener("click", () => {
    document.getElementById("aiModelPop").classList.add("hidden");
  });
  document.getElementById("aiEffortSwitch").onclick = () => {
    selectedEffort = selectedEffort === "low" ? "high" : "low";
    localStorage.setItem("mahyrai-ai-effort", selectedEffort);
    updateModelButton();
  };

  document.getElementById("aiSend").onclick = () => sendPrompt(onDraftCreated);
  document.getElementById("aiStop").onclick = async () => {
    if (abortCtrl) abortCtrl.abort();
    if (activeSessionId) await apiFetch(`/api/ai/sessions/${activeSessionId}/stop`, { method: "POST" });
  };
  document.getElementById("aiPrompt").onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendPrompt(onDraftCreated);
    }
  };
}

async function loadModels() {
  modelsCache = await apiFetch("/api/ai/models");
  const list = document.getElementById("aiModelList");
  list.innerHTML = "";
  for (const m of modelsCache) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `aimodel-item ${m.id === selectedModel ? "sel" : ""}`;
    btn.innerHTML = `<div class="t"><span>${m.name}</span><span class="chk">✓</span></div><div class="d">${m.description}</div>`;
    btn.onclick = () => {
      selectedModel = m.id;
      localStorage.setItem("mahyrai-ai-model", selectedModel);
      document.querySelectorAll(".aimodel-item").forEach((el) => el.classList.remove("sel"));
      btn.classList.add("sel");
      updateModelButton();
      document.getElementById("aiModelPop").classList.add("hidden");
    };
    list.appendChild(btn);
  }
  updateModelButton();
}

function updateModelButton() {
  const m = modelsCache.find((x) => x.id === selectedModel) || { name: selectedModel };
  const effortLabel = selectedEffort === "high" ? "High" : "Low";
  document.getElementById("aiModelLabel").textContent = `${m.name} (${effortLabel})`;
  const sw = document.getElementById("aiEffortSwitch");
  sw.classList.toggle("on", selectedEffort === "high");
  sw.setAttribute("aria-pressed", String(selectedEffort === "high"));
}

function renderMediaBar() {
  const bar = document.getElementById("aiMediaBar");
  bar.innerHTML = "";
  bar.classList.toggle("has", pendingAttachments.length > 0);
  pendingAttachments.forEach((att, idx) => {
    const chip = document.createElement("div");
    chip.className = "aiatt";
    chip.innerHTML = `<div class="filechip">${att.filename}</div><button type="button" class="x">×</button>`;
    chip.querySelector(".x").onclick = () => { pendingAttachments.splice(idx, 1); renderMediaBar(); };
    bar.appendChild(chip);
  });
}

async function loadSessions() {
  const sessions = await apiFetch("/api/ai/sessions");
  const list = document.getElementById("aiSessionList");
  list.innerHTML = "";
  for (const s of sessions) {
    const row = document.createElement("div");
    row.className = `item clickable ${s.id === activeSessionId ? "selected" : ""}`;
    const dotCls = s.status === "running" ? "run" : s.status === "error" ? "bad" : "ok";
    row.innerHTML = `<span class="dot ${dotCls}"></span><span class="name">${s.title}</span><button class="aikebab" type="button" title="Delete session">×</button>`;
    row.onclick = async (e) => {
      if (e.target.closest(".aikebab")) {
        await apiFetch(`/api/ai/sessions/${s.id}`, { method: "DELETE" });
        if (activeSessionId === s.id) activeSessionId = null;
        await loadSessions();
        return;
      }
      activeSessionId = s.id;
      const full = await apiFetch(`/api/ai/sessions/${s.id}`);
      renderChat(full);
      await loadSessions();
    };
    list.appendChild(row);
  }
}

function renderChat(session) {
  document.getElementById("aiSessionTitle").textContent = session.title;
  const chat = document.getElementById("aiChat");
  chat.innerHTML = "";
  const msgs = session.messages || [];
  if (!msgs.length) {
    chat.innerHTML = `<div class="sys">Describe a requirement, paste a failed run, or attach a screenshot…</div>`;
    return;
  }
  for (const msg of msgs) {
    const div = document.createElement("div");
    div.className = `msg ${msg.role === "user" ? "user" : "ai"}`;
    div.textContent = msg.content;
    chat.appendChild(div);
  }
  chat.scrollTop = chat.scrollHeight;
}

async function sendPrompt(onDraftCreated) {
  const promptEl = document.getElementById("aiPrompt");
  const text = promptEl.value.trim();
  if (!text) return;

  if (!activeSessionId) {
    const s = await apiFetch("/api/ai/sessions", {
      method: "POST",
      body: JSON.stringify({ model: selectedModel, reasoning_effort: selectedEffort }),
    });
    activeSessionId = s.id;
  }

  const chat = document.getElementById("aiChat");
  const userDiv = document.createElement("div");
  userDiv.className = "msg user";
  userDiv.textContent = text;
  chat.appendChild(userDiv);

  const loader = document.createElement("div");
  loader.className = "sys load";
  loader.innerHTML = `<span class="ai-dots"><span></span><span></span><span></span></span><span>Thinking…</span>`;
  chat.appendChild(loader);
  chat.scrollTop = chat.scrollHeight;

  promptEl.value = "";
  const atts = [...pendingAttachments];
  const runId = pendingRunId;
  pendingAttachments = [];
  pendingRunId = null;
  renderMediaBar();

  document.getElementById("aiSend").classList.add("hidden");
  document.getElementById("aiStop").classList.remove("hidden");
  abortCtrl = new AbortController();

  try {
    const resp = await fetch(`/api/ai/sessions/${activeSessionId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Workspace": getWorkspace() },
      body: JSON.stringify({
        content: text,
        model: selectedModel,
        reasoning_effort: selectedEffort,
        attachments: atts,
        run_id: runId,
      }),
      signal: abortCtrl.signal,
    });
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop() || "";
      for (const part of parts) {
        const lines = part.split("\n");
        const evt = lines.find((l) => l.startsWith("event:"))?.slice(6).trim();
        const dataStr = lines.find((l) => l.startsWith("data:"))?.slice(5).trim();
        if (!dataStr) continue;
        const data = JSON.parse(dataStr);
        if (evt === "thinking") {
          const t = document.createElement("div");
          t.className = "think";
          t.innerHTML = `<details><summary>💭 Thinking</summary><div class="think-body">${data.summary}</div></details>`;
          chat.insertBefore(t, loader);
        } else if (evt === "tool") {
          const tl = document.createElement("div");
          tl.className = "tool";
          tl.innerHTML = `<details><summary><span class="tname">${data.name}</span> <span class="thint">${data.hint}</span> <span class="tstat ok">· ✓</span></summary><div class="tool-body">${data.output || ""}</div></details>`;
          chat.insertBefore(tl, loader);
        } else if (evt === "message") {
          const aiDiv = document.createElement("div");
          aiDiv.className = "msg ai";
          aiDiv.textContent = data.content;
          chat.insertBefore(aiDiv, loader);
          if (data.draft && onDraftCreated) onDraftCreated(data.draft);
        }
      }
      chat.scrollTop = chat.scrollHeight;
    }
  } finally {
    loader.remove();
    document.getElementById("aiSend").classList.remove("hidden");
    document.getElementById("aiStop").classList.add("hidden");
    abortCtrl = null;
    await loadSessions();
  }
}
