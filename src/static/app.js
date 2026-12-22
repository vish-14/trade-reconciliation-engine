// The dashboard only calls the public API. It holds no data of its own.

const RULES = {
  R01: ["Duplicate trade reference", "High"],
  R02: ["Possible double booking", "Medium"],
  R03: ["Missing mandatory field", "High"],
  R04: ["Unknown account or security", "High"],
  R05: ["Trade with no settlement", "High"],
  R06: ["Settlement with no trade", "High"],
  R07: ["Quantity or amount mismatch", "High"],
  R08: ["Settlement date is not T+1", "Medium"],
  R09: ["Late or missing affirmation", "Medium"],
  R10: ["Unusual price", "Low"],
};
const PAGE_SIZE = 25;

// What the user is looking at.
const state = { runId: null, ruleId: "", severity: "", offset: 0 };

const $ = (id) => document.getElementById(id);

// Creates an element. Text is set with textContent, so data can never run as HTML.
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json();
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${response.status})`);
  }
  return body;
}

// Runs an action and shows any error in the summary line.
async function attempt(action) {
  try {
    await action();
  } catch (error) {
    $("summary").textContent = `Something went wrong: ${error.message}`;
  }
}

async function loadRunList() {
  const { items } = await api("/v1/runs");
  $("run-select").replaceChildren(...items.map((run) => {
    const started = new Date(run.started_at).toLocaleString();
    const option = element("option", `${run.run_id}, ${started}`);
    option.value = run.run_id;
    return option;
  }));
  if (!items.length) {
    $("summary").textContent = "No runs yet. Load some data, then choose Run checks.";
    return;
  }
  await showRun(items[0].run_id);
}

async function showRun(runId) {
  Object.assign(state, { runId, ruleId: "", offset: 0 });
  $("run-select").value = runId;
  const run = await api(`/v1/runs/${runId}`);
  showSummary(run);
  showRules(run);
  await showFindings();
}

function showSummary(run) {
  if (run.status !== "COMPLETED") {
    $("summary").textContent = run.status === "FAILED"
      ? `Run ${run.run_id} failed. No findings were saved.`
      : `Run ${run.run_id} is still running.`;
    return;
  }
  const seconds = (new Date(run.finished_at) - new Date(run.started_at)) / 1000;
  const { HIGH, MEDIUM, LOW } = run.by_severity;
  $("summary").textContent =
    `${run.total_findings.toLocaleString()} findings in ${run.rows_checked.toLocaleString()} rows: ` +
    `${HIGH} high, ${MEDIUM} medium, ${LOW} low. Checked in ${seconds.toFixed(1)} seconds.`;
}

function showRules(run) {
  const largest = Math.max(1, ...Object.values(run.by_rule));
  $("rules").tBodies[0].replaceChildren(...Object.entries(RULES).map(([ruleId, [name, severity]]) => {
    const count = run.by_rule[ruleId] || 0;
    const row = element("tr", "", "clickable");
    row.dataset.rule = ruleId;

    const idCell = element("td");
    idCell.append(element("button", ruleId));
    const barCell = element("td", "", "bar-cell");
    const bar = element("div", "", "bar");
    bar.style.width = `${(100 * count) / largest}%`;
    barCell.append(bar);

    row.append(idCell, element("td", name), element("td", severity),
               element("td", count.toLocaleString(), "number"), barCell);
    row.addEventListener("click", () => chooseRule(state.ruleId === ruleId ? "" : ruleId));
    return row;
  }));
}

function chooseRule(ruleId) {
  Object.assign(state, { ruleId, offset: 0 });
  attempt(showFindings);
}

async function showFindings() {
  const query = new URLSearchParams({ run_id: state.runId, limit: PAGE_SIZE, offset: state.offset });
  if (state.ruleId) query.set("rule_id", state.ruleId);
  if (state.severity) query.set("severity", state.severity);
  const { items, total } = await api(`/v1/findings?${query}`);

  for (const row of $("rules").tBodies[0].rows) {
    const selected = row.dataset.rule === state.ruleId;
    row.classList.toggle("selected", selected);
    row.querySelector("button").setAttribute("aria-pressed", selected);
  }
  $("findings-heading").textContent = state.ruleId ? `${state.ruleId}: ${RULES[state.ruleId][0]}` : "All findings";
  $("clear-rule").hidden = !state.ruleId;

  const body = $("findings").tBodies[0];
  body.replaceChildren(...items.map(findingRow));
  if (!items.length) {
    const cell = element("td", "No findings match these filters.", "quiet");
    cell.colSpan = 4;
    const row = element("tr");
    row.append(cell);
    body.append(row);
  }
  $("page-info").textContent = total
    ? `${state.offset + 1} to ${state.offset + items.length} of ${total.toLocaleString()}` : "";
  $("previous").disabled = state.offset === 0;
  $("next").disabled = state.offset + PAGE_SIZE >= total;
}

function findingRow(finding) {
  const row = element("tr", "", "clickable");
  const problemCell = element("td");
  const button = element("button", finding.message);
  button.style.textAlign = "left";
  button.setAttribute("aria-expanded", "false");
  problemCell.append(button);
  const source = finding.table_name === "stg_trades" ? "trades" : "settlements";
  row.append(
    element("td", finding.rule_id),
    element("td", finding.trade_ref || "none", finding.trade_ref ? "nowrap" : "quiet"),
    problemCell,
    element("td", `${source} ${finding.row_id}`, "nowrap quiet"),
  );
  row.addEventListener("click", () => {
    const open = row.nextElementSibling?.classList.contains("evidence");
    if (open) row.nextElementSibling.remove();
    else row.after(evidenceRow(finding.evidence));
    button.setAttribute("aria-expanded", String(!open));
  });
  return row;
}

function evidenceRow(evidence) {
  const list = element("dl");
  for (const [key, value] of Object.entries(evidence)) {
    list.append(element("dt", key.replaceAll("_", " ")), element("dd", formatValue(value)));
  }
  const cell = element("td");
  cell.colSpan = 4;
  cell.append(list);
  const row = element("tr", "", "evidence");
  row.append(cell);
  return row;
}

function formatValue(value) {
  if (value === null) return "none";
  if (value === true) return "yes";
  if (value === false) return "no";
  if (Array.isArray(value)) return value.join(", ");
  return String(value);
}

async function runChecks() {
  const button = $("run-button");
  button.disabled = true;
  button.textContent = "Running";
  try {
    const { run_id: runId } = await api("/v1/run", { method: "POST" });
    while ((await api(`/v1/runs/${runId}`)).status === "RUNNING") {
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
    await loadRunList();
  } finally {
    button.disabled = false;
    button.textContent = "Run checks";
  }
}

$("run-button").addEventListener("click", () => attempt(runChecks));
$("run-select").addEventListener("change", (event) => attempt(() => showRun(Number(event.target.value))));
$("clear-rule").addEventListener("click", () => chooseRule(""));
$("severity-select").addEventListener("change", (event) => {
  Object.assign(state, { severity: event.target.value, offset: 0 });
  attempt(showFindings);
});
$("previous").addEventListener("click", () => {
  state.offset -= PAGE_SIZE;
  attempt(showFindings);
});
$("next").addEventListener("click", () => {
  state.offset += PAGE_SIZE;
  attempt(showFindings);
});

attempt(loadRunList);
