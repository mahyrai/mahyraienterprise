import { apiFetch, getWorkspace } from "./api.js";

const expandedIds = new Set();
let saveTimer = null;

export async function loadScenarios(moduleId = "") {
  const params = new URLSearchParams();
  if (moduleId) params.set("module_id", moduleId);
  const searchEl = document.getElementById("modSearch");
  if (searchEl && searchEl.value.trim()) params.set("search", searchEl.value.trim());

  const scenarios = await apiFetch(`/api/scenarios?${params.toString()}`);
  renderScenariosTable(scenarios, moduleId);
  return scenarios;
}

function renderScenariosTable(scenarios, moduleId) {
  const tbody = document.getElementById("scenarios-tbody");
  tbody.innerHTML = "";

  const suites = scenarios.filter((s) => s.type === "suite");
  const childBySuite = {};
  for (const s of scenarios) {
    if (s.suite_id) {
      (childBySuite[s.suite_id] = childBySuite[s.suite_id] || []).push(s);
    }
  }
  const standaloneTcs = scenarios.filter((s) => s.type !== "suite" && !s.suite_id);
  const allTcs = scenarios.filter((s) => s.type !== "suite");

  document.getElementById("sc-summary").textContent =
    `Showing ${suites.length} Suite${suites.length === 1 ? "" : "s"} · ${allTcs.length} TC${allTcs.length === 1 ? "" : "s"}`;

  let idx = 0;

  if (suites.length) {
    const sep = document.createElement("tr");
    sep.className = "sec-sep";
    sep.innerHTML = `<td colspan="4">Test Suites (${suites.length})</td>`;
    tbody.appendChild(sep);

    for (const suite of suites) {
      idx += 1;
      const open = expandedIds.has(suite.id);
      const children = childBySuite[suite.id] || [];
      const dotCls = suite.ever_passed ? "passed" : "none";
      const tr = document.createElement("tr");
      tr.className = `sc-sum sc-suite ${open ? "open" : ""}`;
      tr.innerHTML = `
        <td class="col-chk"><button class="exp-arrow" type="button">${open ? "▾" : "▸"}</button></td>
        <td class="col-num">${idx}</td>
        <td class="nm">
          <span class="dot ${dotCls}" title="${suite.ever_passed ? "Ever passed" : "Unverified"}">${suite.ever_passed ? "✓" : ""}</span>
          <span class="sctitle">${suite.title}</span>
          <span class="suite-pill">SUITE · ${children.length} TCs</span>
          <span class="suite-code">${suite.code}</span>
        </td>
        <td class="col-act">
          <div class="act-btns">
            <span class="rowrun-slot" aria-hidden="true"></span>
            <a class="rowrun" href="/runner?focus=${encodeURIComponent(suite.code)}&ws=${encodeURIComponent(getWorkspace())}" title="Open Runner">▶</a>
          </div>
        </td>
      `;
      tr.onclick = (e) => {
        if (e.target.closest("a")) return;
        if (expandedIds.has(suite.id)) expandedIds.delete(suite.id);
        else expandedIds.add(suite.id);
        renderScenariosTable(scenarios, moduleId);
      };
      tbody.appendChild(tr);

      if (open) {
        children.forEach((tc, cIdx) => {
          const tcOpen = expandedIds.has(tc.id);
          const tcDot = tc.ever_passed ? "passed" : "none";
          const sub = document.createElement("tr");
          sub.className = `sc-sub ${tcOpen ? "open" : ""}`;
          sub.innerHTML = `
            <td class="col-chk"><button class="exp-arrow" type="button">${tcOpen ? "▾" : "▸"}</button></td>
            <td class="col-num">${idx}.${cIdx + 1}</td>
            <td class="nm">
              <span class="dot ${tcDot}">${tc.ever_passed ? "✓" : ""}</span>
              <span class="sctitle">${tc.title}</span>
              ${tc.status === "draft" ? `<span class="badge draft" style="margin-left:8px">draft</span>` : ""}
              <span class="suite-code">${tc.code}</span>
            </td>
            <td class="col-act">
              <div class="act-btns">
                <span class="rowrun-slot"></span>
                <a class="rowrun" href="/runner?focus=${encodeURIComponent(tc.code)}&ws=${encodeURIComponent(getWorkspace())}" title="Run TC">▶</a>
              </div>
            </td>
          `;
          sub.onclick = (e) => {
            if (e.target.closest("a")) return;
            if (expandedIds.has(tc.id)) expandedIds.delete(tc.id);
            else expandedIds.add(tc.id);
            renderScenariosTable(scenarios, moduleId);
          };
          tbody.appendChild(sub);
          if (tcOpen) tbody.appendChild(buildDetailRow(tc, true, () => loadScenarios(moduleId)));
        });
      }
    }
  }

  if (standaloneTcs.length) {
    const sep = document.createElement("tr");
    sep.className = "sec-sep";
    sep.innerHTML = `<td colspan="4">Individual Test Cases (${standaloneTcs.length})</td>`;
    tbody.appendChild(sep);

    for (const tc of standaloneTcs) {
      idx += 1;
      const open = expandedIds.has(tc.id);
      const dotCls = tc.ever_passed ? "passed" : "none";
      const tr = document.createElement("tr");
      tr.className = `sc-sum ${open ? "open" : ""}`;
      tr.innerHTML = `
        <td class="col-chk"><button class="exp-arrow" type="button">${open ? "▾" : "▸"}</button></td>
        <td class="col-num">${idx}</td>
        <td class="nm">
          <span class="dot ${dotCls}">${tc.ever_passed ? "✓" : ""}</span>
          <span class="sctitle">${tc.title}</span>
          ${tc.status === "draft" ? `<span class="badge draft" style="margin-left:8px">draft</span>` : ""}
          <span class="suite-code">${tc.code}</span>
        </td>
        <td class="col-act">
          <div class="act-btns">
            ${tc.status === "draft" ? `<button class="rowrun btn-approve" type="button" title="Approve Draft">✓</button>` : `<span class="rowrun-slot"></span>`}
            <a class="rowrun" href="/runner?focus=${encodeURIComponent(tc.code)}&ws=${encodeURIComponent(getWorkspace())}" title="Run TC">▶</a>
          </div>
        </td>
      `;
      tr.onclick = async (e) => {
        if (e.target.closest("a")) return;
        if (e.target.closest(".btn-approve")) {
          await apiFetch(`/api/scenarios/${encodeURIComponent(tc.code)}`, {
            method: "PUT",
            body: JSON.stringify({ status: "active" }),
          });
          await loadScenarios(moduleId);
          return;
        }
        if (expandedIds.has(tc.id)) expandedIds.delete(tc.id);
        else expandedIds.add(tc.id);
        renderScenariosTable(scenarios, moduleId);
      };
      tbody.appendChild(tr);
      if (open) tbody.appendChild(buildDetailRow(tc, false, () => loadScenarios(moduleId)));
    }
  }
}

function buildDetailRow(sc, isSub, onSaved) {
  const tr = document.createElement("tr");
  tr.className = isSub ? "sc-detail sc-sub-detail" : "sc-detail";
  const td = document.createElement("td");
  td.colSpan = 4;

  const grid = document.createElement("div");
  grid.className = "sc-detail-grid";

  const stepsHtml = (sc.steps || [])
    .map((s) => `<li><span class="mono">${s.keyword}</span> ${s.target || ""} ${s.value ? `→ <span class="mono">${s.value}</span>` : ""}</li>`)
    .join("");
  const col1 = document.createElement("div");
  col1.className = "sc-detail-col";
  col1.innerHTML = `<h4>Steps</h4><div class="pop"><ol class="poplist">${stepsHtml || "<li class='dim'>No steps yet</li>"}</ol></div>`;

  const col2 = document.createElement("div");
  col2.className = "sc-detail-col";
  col2.innerHTML = `<h4>Test Data</h4>`;
  const dataPop = document.createElement("div");
  dataPop.className = "pop fieldlist";
  const vars = sc.vars || [];
  if (!vars.length) {
    dataPop.innerHTML = `<span class="dim" style="font-size:12px">No test variables</span>`;
  } else {
    for (const v of vars) {
      if (v.field_type === "checkbox") {
        const lbl = document.createElement("label");
        lbl.className = "vcheck";
        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = v.value === "true";
        chk.onchange = () => { v.value = String(chk.checked); queueSaveVars(sc.code, vars, onSaved); };
        lbl.appendChild(chk);
        lbl.appendChild(document.createTextNode(v.key));
        dataPop.appendChild(lbl);
      } else {
        const inp = document.createElement("input");
        inp.className = "vfield";
        inp.value = v.value || "";
        inp.placeholder = `${v.key} (${v.env})`;
        inp.oninput = () => { v.value = inp.value; queueSaveVars(sc.code, vars, onSaved); };
        dataPop.appendChild(inp);
      }
    }
  }
  col2.appendChild(dataPop);

  const col3 = document.createElement("div");
  col3.className = "sc-detail-col";
  col3.innerHTML = `<h4>Expected Result</h4><div class="pop"><ol class="poplist"><li>${sc.expected_result || "<span class='dim'>—</span>"}</li></ol></div>`;

  grid.appendChild(col1);
  grid.appendChild(col2);
  grid.appendChild(col3);
  td.appendChild(grid);
  tr.appendChild(td);
  return tr;
}

function queueSaveVars(scenarioCode, vars) {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(async () => {
    await apiFetch(`/api/scenarios/${encodeURIComponent(scenarioCode)}`, {
      method: "PUT",
      body: JSON.stringify({
        vars: vars.map(({ env, key, value, field_type, options_json }) => ({
          env, key, value, field_type, options_json,
        })),
      }),
    });
    const st = document.getElementById("sc-health");
    if (st) st.textContent = `Saved ${scenarioCode}`;
  }, 450);
}
