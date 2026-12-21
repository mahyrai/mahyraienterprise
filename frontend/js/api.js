export function getWorkspace() {
  return document.getElementById("ws-input").value.trim() || "default";
}

export async function apiFetch(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    "X-Workspace": getWorkspace(),
    ...(options.headers || {}),
  };
  const resp = await fetch(path, { ...options, headers });
  if (!resp.ok) {
    const detail = await resp.text();
    throw new Error(`${resp.status}: ${detail}`);
  }
  if (resp.status === 204) return null;
  return resp.json();
}
