export function getWorkspace() {
  const input = document.getElementById("ws-input");
  if (input && input.value.trim()) return input.value.trim();
  const params = new URLSearchParams(location.search);
  return (params.get("ws") || "default").trim();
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
