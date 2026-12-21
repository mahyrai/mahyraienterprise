import { apiFetch, getWorkspace } from "./api.js";

export async function initConfigTab() {
  await loadCapabilities();
  await loadSideload();

  document.getElementById("capsSaveBtn").onclick = async () => {
    const raw = document.getElementById("capsEditor").value;
    const parsed = JSON.parse(raw);
    await apiFetch("/api/capabilities", { method: "PUT", body: JSON.stringify(parsed) });
    const toast = document.getElementById("toast");
    if (toast) {
      toast.textContent = "Capabilities saved";
      toast.style.opacity = "1";
      setTimeout(() => { toast.style.opacity = "0"; }, 1800);
    }
  };

  document.getElementById("apkUploadBtn").onclick = () => document.getElementById("apkFileInput").click();
  document.getElementById("apkFileInput").onchange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    await fetch("/api/sideload", {
      method: "POST",
      headers: { "X-Workspace": getWorkspace() },
      body: fd,
    });
    e.target.value = "";
    await loadSideload();
  };
}

async function loadCapabilities() {
  const caps = await apiFetch("/api/capabilities");
  document.getElementById("capsEditor").value = JSON.stringify(caps, null, 2);
}

async function loadSideload() {
  const list = document.getElementById("apkList");
  const pkgs = await apiFetch("/api/sideload");
  list.innerHTML = "";
  if (!pkgs.length) {
    list.innerHTML = `<div class="apk-empty">No packages uploaded yet (.apk, .apks, .xapk, .ipa).</div>`;
    return;
  }
  for (const p of pkgs) {
    const row = document.createElement("div");
    row.className = "apk-row";
    const mb = (p.size_bytes / (1024 * 1024)).toFixed(2);
    row.innerHTML = `
      <span class="nm">${p.name}</span>
      <span class="sz">${mb} MB</span>
      <button type="button" class="btn ghost btn-rename" style="height:26px;font-size:11.5px;padding:0 10px">Rename</button>
      <button type="button" class="btn ghost btn-install" style="height:26px;font-size:11.5px;padding:0 10px">Install</button>
      <button type="button" class="btn ghost btn-del" style="height:26px;font-size:11.5px;padding:0 10px;color:var(--bad)">Delete</button>
    `;
    row.querySelector(".btn-rename").onclick = async () => {
      const next = prompt("New filename:", p.name);
      if (!next || next === p.name) return;
      await apiFetch(`/api/sideload/${encodeURIComponent(p.name)}`, {
        method: "PATCH",
        body: JSON.stringify({ new_name: next }),
      });
      await loadSideload();
    };
    row.querySelector(".btn-install").onclick = async () => {
      await apiFetch(`/api/sideload/${encodeURIComponent(p.name)}/install`, { method: "POST" });
    };
    row.querySelector(".btn-del").onclick = async () => {
      await apiFetch(`/api/sideload/${encodeURIComponent(p.name)}`, { method: "DELETE" });
      await loadSideload();
    };
    list.appendChild(row);
  }
}
