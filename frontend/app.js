const state = {
  evaluations: [],
  executions: [],
  testCases: [],
  traces: [],
  regressions: [],
  batches: [],
  flakyTests: [],
  loading: true,
  error: null,
  evalFilters: { version: "all", status: "all", flow: "all", severity: "all", minScore: "" },
};

const app = document.getElementById("app");
const breadcrumb = document.getElementById("breadcrumb");
const toast = document.getElementById("toast");

async function api(path) {
  const response = await fetch(path);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* use status */ }
    throw new Error(detail);
  }
  return response.json();
}

async function loadData() {
  state.loading = true;
  state.error = null;
  render();
  try {
    const [evaluations, executions, testCases, traces, regressions, batches, flakyTests] = await Promise.all([
      api("/api/v1/evaluations?limit=100"),
      api("/api/v1/runs?limit=100"),
      api("/api/v1/test-cases?limit=100"),
      api("/api/v1/traces?limit=100"),
      api("/api/v1/regressions?limit=100"),
      api("/api/v1/batches?limit=100"),
      api("/api/v1/flaky-tests?limit=100"),
    ]);
    state.evaluations = evaluations;
    state.executions = executions;
    state.testCases = testCases;
    state.traces = traces;
    state.regressions = regressions;
    state.batches = batches;
    state.flakyTests = flakyTests;
  } catch (error) {
    state.error = error.message;
  } finally {
    state.loading = false;
    render();
  }
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>'"]/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
  }[character]));
}

function shortId(value, size = 18) {
  const text = String(value || "");
  return text.length > size ? `${text.slice(0, size)}…` : text;
}

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function formatScore(value) {
  return value === null || value === undefined ? "—" : `${Number(value).toFixed(1)}`;
}

function caseById(id) { return state.testCases.find(item => item.test_case_id === id); }
function evalById(id) { return state.evaluations.find(item => item.evaluation_id === id); }
function runById(id) { return state.executions.find(item => item.execution_id === id); }
function flowForEvaluation(evaluation) {
  const testCase = caseById(evaluation?.test_case_id);
  return testCase?.tags?.find(tag => ["support", "sales", "booking"].includes(tag)) || "unknown";
}
function criticalCount(evaluation) { return evaluation?.critical_failures?.length || 0; }
function passClass(value) { return value ? "pass" : "fail"; }
function badge(value, label = value ? "Passed" : "Failed") { return `<span class="badge ${passClass(value)}">${escapeHtml(label)}</span>`; }
function emptyState(title, text = "There is nothing to show yet.") { return `<div class="empty-state"><div><strong>${escapeHtml(title)}</strong><span>${escapeHtml(text)}</span></div></div>`; }
function pageHeading(eyebrow, title, subtitle, action = "") {
  return `<div class="page-heading"><div><div class="eyebrow">${escapeHtml(eyebrow)}</div><h1>${escapeHtml(title)}</h1><p class="lede">${escapeHtml(subtitle)}</p></div>${action}</div>`;
}

function filteredEvaluations() {
  const filters = state.evalFilters;
  return state.evaluations.filter(item => {
    const flow = flowForEvaluation(item);
    const severity = item.rule_results?.some(rule => !rule.passed && rule.severity === "critical") ? "critical" :
      item.rule_results?.some(rule => !rule.passed && rule.severity === "major") ? "major" :
      item.rule_results?.some(rule => !rule.passed && rule.severity === "minor") ? "minor" : "none";
    return (filters.version === "all" || item.agent_version === filters.version) &&
      (filters.status === "all" || (filters.status === "passed" ? item.passed : !item.passed)) &&
      (filters.flow === "all" || flow === filters.flow) &&
      (filters.severity === "all" || severity === filters.severity) &&
      (!filters.minScore || Number(item.overall_score) >= Number(filters.minScore));
  });
}

function metricCards() {
  const evaluated = state.evaluations;
  const passed = evaluated.filter(item => item.passed).length;
  const average = evaluated.length ? evaluated.reduce((sum, item) => sum + Number(item.overall_score || 0), 0) / evaluated.length : 0;
  const versions = new Set(evaluated.map(item => item.agent_version));
  const critical = evaluated.reduce((sum, item) => sum + criticalCount(item), 0);
  return `<div class="metric-grid">
    <div class="metric-card"><div class="metric-label">Total executions</div><div class="metric-value">${state.executions.length}</div><div class="metric-note">Recorded runs</div></div>
    <div class="metric-card"><div class="metric-label">Total evaluations</div><div class="metric-value">${evaluated.length}</div><div class="metric-note">Persisted results</div></div>
    <div class="metric-card"><div class="metric-label">Pass rate</div><div class="metric-value">${evaluated.length ? Math.round((passed / evaluated.length) * 100) : 0}%</div><div class="metric-note">Based on available evaluations</div></div>
    <div class="metric-card"><div class="metric-label">Average score</div><div class="metric-value">${formatScore(average)}</div><div class="metric-note">Out of 100</div></div>
    <div class="metric-card ${critical ? "alert" : ""}"><div class="metric-label">Critical failures</div><div class="metric-value">${critical}</div><div class="metric-note">Across evaluations · ${versions.size} version${versions.size === 1 ? "" : "s"}</div></div>
  </div>`;
}

function distributionPanel() {
  const total = state.evaluations.length;
  const passed = state.evaluations.filter(item => item.passed).length;
  const degrees = total ? Math.round((passed / total) * 360) : 0;
  return `<section class="panel"><div class="panel-header"><div><h2>Pass / fail distribution</h2><p>Evaluation outcomes in the current dataset</p></div></div>
    <div class="chart-area"><div class="donut" style="background: conic-gradient(var(--green) 0deg ${degrees}deg, var(--red) ${degrees}deg 360deg)"><div class="donut-label"><strong>${total ? Math.round((passed / total) * 100) : 0}%</strong><span>pass rate</span></div></div>
    <div class="legend"><div class="legend-row"><span class="legend-swatch" style="background:var(--green)"></span>Passed <strong>${passed}</strong></div><div class="legend-row"><span class="legend-swatch" style="background:var(--red)"></span>Failed <strong>${total - passed}</strong></div><div class="legend-row"><span class="legend-swatch" style="background:#dfe3ea"></span>Total <strong>${total}</strong></div></div></div></section>`;
}

function versionPanel() {
  const versions = ["v1", "v2"].map(version => {
    const items = state.evaluations.filter(item => item.agent_version === version);
    const avg = items.length ? items.reduce((sum, item) => sum + Number(item.overall_score || 0), 0) / items.length : 0;
    return { version, count: items.length, avg, passRate: items.length ? (items.filter(item => item.passed).length / items.length) * 100 : 0 };
  });
  const max = Math.max(100, ...versions.map(item => item.avg));
  return `<section class="panel"><div class="panel-header"><div><h2>Version performance</h2><p>Average score from persisted evaluations</p></div><a class="link" href="#/comparison">Compare</a></div><div class="bar-chart">${versions.map(item => `<div class="bar-row"><div class="bar-label">${item.version.toUpperCase()}</div><div class="bar-track"><div class="bar-fill ${item.version === "v2" ? "v2" : ""}" style="width:${(item.avg / max) * 100}%"></div></div><div class="bar-value">${item.count ? formatScore(item.avg) : "—"}</div></div>`).join("")}</div><div class="subtle" style="margin-top:20px">${versions.map(item => `${item.version.toUpperCase()}: ${item.count ? `${Math.round(item.passRate)}% pass` : "no data"}`).join(" · ")}</div></section>`;
}

function recentTable(items = state.evaluations.slice().sort((a,b) => new Date(b.evaluated_at) - new Date(a.evaluated_at)).slice(0, 8)) {
  if (!items.length) return emptyState("No evaluations yet", "Run and evaluate a golden test case to see results here.");
  return `<div class="table-wrap"><table><thead><tr><th>Evaluation</th><th>Test case</th><th>Version</th><th>Score</th><th>Status</th><th>Critical</th><th>Evaluated</th></tr></thead><tbody>${items.map(item => `<tr><td><a href="#/evaluations/${encodeURIComponent(item.evaluation_id)}">${escapeHtml(shortId(item.evaluation_id))}</a></td><td>${escapeHtml(shortId(item.test_case_id))}</td><td><span class="tag">${escapeHtml(item.agent_version)}</span></td><td class="score">${formatScore(item.overall_score)}</td><td>${badge(item.passed)}</td><td>${criticalCount(item) || "—"}</td><td>${escapeHtml(formatDate(item.evaluated_at))}</td></tr>`).join("")}</tbody></table></div>`;
}

function overview() {
  return `${pageHeading("A17 / Overview", "Assurance overview", "A compact view of how your agent versions are behaving across evaluated scenarios.", `<button class="button" onclick="location.hash='#/evaluations'">View evaluations <span>→</span></button>`)}${metricCards()}<div class="dashboard-grid">${distributionPanel()}${versionPanel()}</div><section class="panel table-panel"><div class="table-head"><div><h2>Recent evaluations</h2><p class="subtle">The latest persisted results from the evaluation engine</p></div><a class="link" href="#/evaluations">View all →</a></div>${recentTable()}</section>`;
}

function filterBar() {
  const f = state.evalFilters;
  return `<div class="filters"><select class="filter-control" data-filter="version"><option value="all">All versions</option><option value="v1" ${f.version === "v1" ? "selected" : ""}>V1</option><option value="v2" ${f.version === "v2" ? "selected" : ""}>V2</option></select><select class="filter-control" data-filter="status"><option value="all">All statuses</option><option value="passed" ${f.status === "passed" ? "selected" : ""}>Passed</option><option value="failed" ${f.status === "failed" ? "selected" : ""}>Failed</option></select><select class="filter-control" data-filter="flow"><option value="all">All flows</option><option value="support" ${f.flow === "support" ? "selected" : ""}>Support</option><option value="sales" ${f.flow === "sales" ? "selected" : ""}>Sales</option><option value="booking" ${f.flow === "booking" ? "selected" : ""}>Booking</option></select><select class="filter-control" data-filter="severity"><option value="all">Any severity</option><option value="critical" ${f.severity === "critical" ? "selected" : ""}>Critical</option><option value="major" ${f.severity === "major" ? "selected" : ""}>Major</option><option value="minor" ${f.severity === "minor" ? "selected" : ""}>Minor</option></select><input class="filter-control" data-filter="minScore" value="${escapeHtml(f.minScore)}" type="number" min="0" max="100" placeholder="Min score" /></div>`;
}

function evaluationsPage() {
  const items = filteredEvaluations();
  return `${pageHeading("A17 / Evaluations", "Evaluation results", "Inspect every rule-backed decision and its evidence.")} ${filterBar()}<section class="panel table-panel"><div class="table-head"><div><h2>${items.length} result${items.length === 1 ? "" : "s"}</h2><p class="subtle">Filters apply to the loaded dataset of up to 100 evaluations.</p></div></div>${recentTable(items)}</section>`;
}

function evaluationDetail(id) {
  const item = evalById(id);
  if (!item) return errorState("Evaluation not found", "The requested evaluation is not in the loaded dataset.");
  const run = runById(item.execution_id);
  return `${pageHeading("A17 / Evaluation", "Evaluation detail", `Evidence for ${shortId(item.evaluation_id)}`, `<a class="button secondary" href="#/runs/${encodeURIComponent(item.execution_id)}">Open execution →</a>`)}<div class="summary-strip"><div class="summary-cell"><span>Status</span><strong>${badge(item.passed)}</strong></div><div class="summary-cell"><span>Overall score</span><strong>${formatScore(item.overall_score)} / 100</strong></div><div class="summary-cell"><span>Agent version</span><strong>${escapeHtml(item.agent_version)}</strong></div><div class="summary-cell"><span>Evaluated</span><strong>${escapeHtml(formatDate(item.evaluated_at))}</strong></div></div><div class="detail-grid"><div class="panel"><div class="panel-header"><div><h2>Deterministic rule results</h2><p>Each result retains its decision and evidence.</p></div></div><div class="rule-list">${(item.rule_results || []).map(rule => `<div class="rule-card ${rule.passed ? "passed" : "failed"}"><div class="rule-top"><div><div class="rule-name">${escapeHtml(rule.rule_name)}</div><div class="rule-message">${escapeHtml(rule.message)}</div></div><div>${badge(rule.passed, rule.passed ? "Pass" : `${rule.severity} failure`)}<div class="subtle" style="margin-top:6px;text-align:right">${formatScore(rule.score)} / 100</div></div></div><div class="evidence"><strong>Evidence:</strong> ${rule.evidence?.length ? rule.evidence.map(escapeHtml).join(" · ") : `<span class="empty-evidence">No evidence recorded.</span>`}</div></div>`).join("")}</div></div><div class="panel"><div class="panel-header"><div><h2>Judge signal</h2><p>Optional model-assisted assessment</p></div></div>${item.judge_result?.available ? `<div class="key-value"><div><span>Model</span><strong>${escapeHtml(item.judge_result.judge_model)}</strong></div><div><span>Score</span><strong>${formatScore(item.judge_result.score)}</strong></div><div><span>Status</span><strong>${badge(item.judge_result.passed)}</strong></div></div><div class="callout" style="margin-top:18px">${escapeHtml(item.judge_result.reasoning)}</div><h3 style="margin-top:22px">Criteria</h3><div class="key-value">${Object.entries(item.judge_result.criteria_results || {}).map(([key, value]) => `<div><span>${escapeHtml(key)}</span><strong>${badge(value)}</strong></div>`).join("")}</div>` : `<div class="callout warning"><strong>Deterministic rules only</strong><br />No LLM provider was configured for this evaluation. The judge is unavailable, not a zero score.</div>`}<h3 style="margin-top:23px">Evaluation metadata</h3><div class="metadata">${escapeHtml(JSON.stringify(item.evaluation_metadata || {}, null, 2))}</div></div></div>${run ? `<div class="subtle" style="margin-top:13px">Related execution: <a class="link" href="#/runs/${encodeURIComponent(run.execution_id)}">${escapeHtml(shortId(run.execution_id))}</a></div>` : ""}`;
}

function executionsPage() {
  if (!state.executions.length) return `${pageHeading("A17 / Executions", "Execution traces", "See what each agent version actually received and returned.")}${emptyState("No executions yet", "Run a golden test case to create an execution trace.")}`;
  return `${pageHeading("A17 / Executions", "Execution traces", "The raw, inspectable record behind every evaluation.")}<section class="panel table-panel"><div class="table-head"><div><h2>${state.executions.length} execution${state.executions.length === 1 ? "" : "s"}</h2></div></div><div class="table-wrap"><table><thead><tr><th>Execution</th><th>Test case</th><th>Version</th><th>Status</th><th>Duration</th><th>Started</th></tr></thead><tbody>${state.executions.map(item => `<tr><td><a href="#/runs/${encodeURIComponent(item.execution_id)}">${escapeHtml(shortId(item.execution_id))}</a></td><td>${escapeHtml(shortId(item.test_case_id))}</td><td><span class="tag">${escapeHtml(item.agent_version)}</span></td><td>${item.status === "succeeded" ? `<span class="badge pass">Succeeded</span>` : `<span class="badge fail">Failed</span>`}</td><td>${escapeHtml(String(item.execution_metadata?.duration_ms ?? "—"))} ms</td><td>${escapeHtml(formatDate(item.started_at))}</td></tr>`).join("")}</tbody></table></div></section>`;
}

function renderMessage(message, kind = "input") {
  const labels = { system: "System input", user: "User input", assistant: "Historical assistant", tool: "Tool evidence" };
  const label = kind === "agent" ? "Agent response" : (labels[message.role] || message.role);
  return `<div class="message-block ${kind === "agent" ? "agent-output" : ""}"><div class="message-label"><span>${escapeHtml(label)}</span><span>${escapeHtml(formatDate(message.timestamp))}</span></div><div class="message-body">${escapeHtml(message.content)}</div></div>`;
}

function runDetail(id) {
  const item = runById(id);
  if (!item) return errorState("Execution not found", "The requested execution is not in the loaded dataset.");
  const evaluation = state.evaluations.find(entry => entry.execution_id === item.execution_id);
  const metadata = item.execution_metadata || {};
  const historical = metadata.historical_assistant_messages || [];
  const tools = metadata.tool_messages || [];
  return `${pageHeading("A17 / Execution", "Execution trace", `Trace ${shortId(item.execution_id)}`, evaluation ? `<a class="button secondary" href="#/evaluations/${encodeURIComponent(evaluation.evaluation_id)}">Open evaluation →</a>` : "")}<div class="summary-strip"><div class="summary-cell"><span>Agent</span><strong>${escapeHtml(item.agent_version)}</strong></div><div class="summary-cell"><span>Status</span><strong>${item.status === "succeeded" ? `<span class="badge pass">Succeeded</span>` : `<span class="badge fail">Failed</span>`}</strong></div><div class="summary-cell"><span>Duration</span><strong>${escapeHtml(String(metadata.duration_ms ?? "—"))} ms</strong></div><div class="summary-cell"><span>Started</span><strong>${escapeHtml(formatDate(item.started_at))}</strong></div></div><div class="trace-columns"><div class="panel"><div class="panel-header"><div><h2>Conversation input</h2><p>Only system and user messages were sent to the agent.</p></div></div><div class="message-list">${(item.input_messages || []).map(message => renderMessage(message)).join("") || emptyState("No input messages")}</div>${item.agent_output ? `<h2 style="margin-top:28px">Agent response</h2>${renderMessage({ role: "assistant", content: item.agent_output.text, timestamp: item.finished_at }, "agent")}<h3 style="margin-top:17px">Structured actions</h3><div class="metadata">${escapeHtml(JSON.stringify(item.agent_output.actions || [], null, 2))}</div>` : `<div class="callout warning" style="margin-top:20px">This execution did not produce an agent response.</div>`}</div><div class="panel"><h2>Trace context</h2><div class="key-value"><div><span>Execution ID</span><strong>${escapeHtml(item.execution_id)}</strong></div><div><span>Test case</span><strong><a class="link" href="#/test-cases/${encodeURIComponent(item.test_case_id)}">${escapeHtml(shortId(item.test_case_id))}</a></strong></div><div><span>Started</span><strong>${escapeHtml(formatDate(item.started_at))}</strong></div><div><span>Finished</span><strong>${escapeHtml(formatDate(item.finished_at))}</strong></div></div><h3 style="margin-top:24px">Historical assistant reference</h3><div class="message-list">${historical.length ? historical.map(message => renderMessage(message)).join("") : `<span class="empty-evidence">None recorded.</span>`}</div><h3 style="margin-top:24px">Tool evidence</h3><div class="message-list">${tools.length ? tools.map(message => renderMessage(message)).join("") : `<span class="empty-evidence">None recorded.</span>`}</div><h3 style="margin-top:24px">Execution metadata</h3><div class="metadata">${escapeHtml(JSON.stringify(metadata, null, 2))}</div>${item.error ? `<div class="callout warning" style="margin-top:16px"><strong>Error</strong><br />${escapeHtml(item.error)}</div>` : ""}</div></div>`;
}

function testCasesPage() {
  if (!state.testCases.length) return `${pageHeading("A17 / Test cases", "Golden test cases", "The source scenarios used to replay agent behavior.")}${emptyState("No test cases yet", "Generate a golden test case from an ingested trace.")}`;
  return `${pageHeading("A17 / Test cases", "Golden test cases", "The source scenarios and expected behavior behind evaluations.")}<section class="panel table-panel"><div class="table-wrap"><table><thead><tr><th>Test case</th><th>Name</th><th>Tags</th><th>Source trace</th><th>Created</th></tr></thead><tbody>${state.testCases.map(item => `<tr><td><a href="#/test-cases/${encodeURIComponent(item.test_case_id)}">${escapeHtml(shortId(item.test_case_id))}</a></td><td>${escapeHtml(item.name)}</td><td>${(item.tags || []).map(tag => `<span class="tag" style="margin-right:4px">${escapeHtml(tag)}</span>`).join("")}</td><td>${escapeHtml(shortId(item.source_trace_id))}</td><td>${escapeHtml(formatDate(item.created_at))}</td></tr>`).join("")}</tbody></table></div></section>`;
}

function testCaseDetail(id) {
  const item = caseById(id);
  if (!item) return errorState("Test case not found", "The requested test case is not in the loaded dataset.");
  const related = state.evaluations.filter(entry => entry.test_case_id === item.test_case_id);
  return `${pageHeading("A17 / Test case", "Golden test case", item.name, `<a class="button secondary" href="#/evaluations">Back to evaluations →</a>`)}<div class="summary-strip"><div class="summary-cell"><span>Test case ID</span><strong>${escapeHtml(shortId(item.test_case_id))}</strong></div><div class="summary-cell"><span>Source trace</span><strong>${escapeHtml(shortId(item.source_trace_id))}</strong></div><div class="summary-cell"><span>Related evaluations</span><strong>${related.length}</strong></div><div class="summary-cell"><span>Tags</span><strong>${escapeHtml((item.tags || []).join(", "))}</strong></div></div><div class="detail-grid"><div class="panel"><h2>Scenario</h2><p class="lede" style="line-height:1.6">${escapeHtml(item.scenario)}</p><h2 style="margin-top:28px">Input messages</h2><div class="message-list">${(item.input_messages || []).map(message => renderMessage(message)).join("")}</div></div><div class="panel"><h2>Expected behaviour</h2><div class="callout">${escapeHtml(item.expected_behavior?.summary || "No summary provided.")}</div><h3 style="margin-top:22px">Required actions</h3><div class="tag-list">${(item.expected_behavior?.required_actions || []).map(value => `<span class="tag">${escapeHtml(value)}</span>`).join("") || `<span class="empty-evidence">None defined.</span>`}</div><h3 style="margin-top:22px">Prohibited actions</h3><div class="tag-list">${(item.expected_behavior?.prohibited_actions || []).map(value => `<span class="badge fail">${escapeHtml(value)}</span>`).join("") || `<span class="empty-evidence">None defined.</span>`}</div><h3 style="margin-top:22px">Must include</h3><div class="tag-list">${(item.expected_behavior?.must_include || []).map(value => `<span class="tag">${escapeHtml(value)}</span>`).join("") || `<span class="empty-evidence">None defined.</span>`}</div><h3 style="margin-top:22px">Related evaluations</h3>${related.length ? related.map(entry => `<div style="padding:9px 0;border-bottom:1px solid var(--line)"><a class="link" href="#/evaluations/${encodeURIComponent(entry.evaluation_id)}">${escapeHtml(shortId(entry.evaluation_id))}</a> · ${escapeHtml(entry.agent_version)} · ${badge(entry.passed)} </div>`).join("") : `<span class="empty-evidence">No evaluations yet.</span>`}</div></div>`;
}

function comparisonPage() {
  const versions = ["v1", "v2"].map(version => {
    const entries = state.evaluations.filter(item => item.agent_version === version);
    return { version, entries, average: entries.length ? entries.reduce((sum, item) => sum + Number(item.overall_score || 0), 0) / entries.length : null, passRate: entries.length ? entries.filter(item => item.passed).length / entries.length * 100 : null, critical: entries.reduce((sum, item) => sum + criticalCount(item), 0) };
  });
  const matchingIds = [...new Set(state.evaluations.map(item => item.test_case_id))].filter(id => versions.every(version => version.entries.some(item => item.test_case_id === id)));
  return `${pageHeading("A17 / Comparison", "Version comparison", "A first look at matching persisted evaluations for V1 and V2.")}<div class="metric-grid" style="grid-template-columns:repeat(2, minmax(0, 1fr))">${versions.map(item => `<div class="metric-card"><div class="metric-label">Agent ${item.version.toUpperCase()}</div><div class="metric-value">${item.average === null ? "—" : formatScore(item.average)}</div><div class="metric-note">${item.entries.length ? `${Math.round(item.passRate)}% pass · ${item.entries.length} evaluation${item.entries.length === 1 ? "" : "s"}` : "No persisted evaluations"}</div></div>`).join("")}</div><section class="panel table-panel"><div class="table-head"><div><h2>Matching test cases</h2><p class="subtle">Only test cases evaluated by both versions are compared.</p></div></div>${matchingIds.length ? `<div class="table-wrap"><table><thead><tr><th>Test case</th><th>V1 score</th><th>V1 status</th><th>V2 score</th><th>V2 status</th><th>Difference</th></tr></thead><tbody>${matchingIds.map(id => { const one = versions[0].entries.find(entry => entry.test_case_id === id); const two = versions[1].entries.find(entry => entry.test_case_id === id); const difference = Number(two.overall_score) - Number(one.overall_score); return `<tr><td>${escapeHtml(shortId(id))}</td><td>${formatScore(one.overall_score)}</td><td>${badge(one.passed)}</td><td>${formatScore(two.overall_score)}</td><td>${badge(two.passed)}</td><td class="score" style="color:${difference >= 0 ? "var(--green)" : "var(--red)"}">${difference >= 0 ? "+" : ""}${difference.toFixed(1)}</td></tr>`; }).join("")}</tbody></table></div>` : emptyState("No matching comparisons", "Evaluate the same test case with both versions to compare them fairly.")}</section><div class="callout" style="margin-top:16px">This view is descriptive, not a complete regression engine. Missing or unmatched evaluations are not treated as failures.</div>`;
}

function regressionForm() {
  return `<section class="panel" style="margin-bottom:16px"><div class="panel-header"><div><h2>Create regression report</h2><p>Compare persisted evaluations by matching test-case ID.</p></div></div><form id="regression-form" class="filters"><select class="filter-control" name="baseline"><option value="v1">Baseline: V1</option><option value="v2">Baseline: V2</option></select><select class="filter-control" name="candidate"><option value="v2">Candidate: V2</option><option value="v1">Candidate: V1</option></select><input class="filter-control" name="threshold" type="number" min="0" max="100" step="0.1" value="5" aria-label="Score change threshold" /><button class="button" type="submit">Create report <span>→</span></button></form><p class="subtle" style="margin:0">Latest evaluation per test case and version is selected deterministically.</p></section>`;
}

function regressionsPage() {
  return `${pageHeading("A17 / Regression", "Regression reports", "Compare two persisted agent versions without rerunning scenarios.")}${regressionForm()}<section class="panel table-panel"><div class="table-head"><div><h2>Saved reports</h2><p class="subtle">Missing evaluations remain separate from regression failures.</p></div></div>${state.regressions.length ? `<div class="table-wrap"><table><thead><tr><th>Report</th><th>Baseline</th><th>Candidate</th><th>Status</th><th>Matched</th><th>Regressions</th><th>Created</th></tr></thead><tbody>${state.regressions.map(item => `<tr><td><a href="#/regressions/${encodeURIComponent(item.report_id)}">${escapeHtml(shortId(item.report_id))}</a></td><td>${escapeHtml(item.baseline_version)}</td><td>${escapeHtml(item.candidate_version)}</td><td><span class="badge ${item.regression_status === "REGRESSION" ? "fail" : item.regression_status === "IMPROVEMENT" ? "pass" : "neutral"}">${escapeHtml(item.regression_status)}</span></td><td>${item.total_matched_comparisons}</td><td>${item.total_regressions}</td><td>${escapeHtml(formatDate(item.created_at))}</td></tr>`).join("")}</tbody></table></div>` : emptyState("No regression reports yet", "Create a report after evaluating both agent versions.")}</section>`;
}

function regressionDetail(id) {
  const report = state.regressions.find(item => item.report_id === id);
  if (!report) return errorState("Regression report not found", "The requested report is not in the loaded dataset.");
  const statusClass = report.regression_status === "REGRESSION" ? "fail" : report.regression_status === "IMPROVEMENT" ? "pass" : "neutral";
  return `${pageHeading("A17 / Regression report", "Regression report", `${shortId(report.report_id)} · ${report.baseline_version} → ${report.candidate_version}`, `<a class="button secondary" href="#/regressions">All reports →</a>`)}<div class="summary-strip"><div class="summary-cell"><span>Status</span><strong><span class="badge ${statusClass}">${escapeHtml(report.regression_status)}</span></strong></div><div class="summary-cell"><span>Matched cases</span><strong>${report.total_matched_comparisons}</strong></div><div class="summary-cell"><span>Regressions</span><strong>${report.total_regressions}</strong></div><div class="summary-cell"><span>Score delta</span><strong>${report.overall_score_delta === null ? "—" : `${report.overall_score_delta >= 0 ? "+" : ""}${Number(report.overall_score_delta).toFixed(1)}`}</strong></div></div><div class="dashboard-grid"><section class="panel"><div class="panel-header"><div><h2>Aggregate comparison</h2><p>Metrics use matched test cases only.</p></div></div><div class="key-value"><div><span>Baseline average</span><strong>${formatScore(report.baseline_average_score)}</strong></div><div><span>Candidate average</span><strong>${formatScore(report.candidate_average_score)}</strong></div><div><span>Baseline pass rate</span><strong>${report.baseline_pass_rate === null ? "—" : `${Number(report.baseline_pass_rate).toFixed(1)}%`}</strong></div><div><span>Candidate pass rate</span><strong>${report.candidate_pass_rate === null ? "—" : `${Number(report.candidate_pass_rate).toFixed(1)}%`}</strong></div><div><span>Unchanged passes</span><strong>${report.unchanged_passes}</strong></div><div><span>Score increases</span><strong>${report.score_increases}</strong></div><div><span>Score decreases</span><strong>${report.score_decreases}</strong></div></div></section><section class="panel"><div class="panel-header"><div><h2>Missing data</h2><p>Not counted as regressions.</p></div></div><div class="key-value"><div><span>Missing candidate</span><strong>${report.missing_candidate_evaluations}</strong></div><div><span>Missing baseline</span><strong>${report.missing_baseline_evaluations}</strong></div><div><span>Unmatched cases</span><strong>${report.unmatched_test_cases}</strong></div><div><span>Unscored executions</span><strong>${report.missing_execution_evaluations}</strong></div><div><span>Excluded records</span><strong>${report.excluded_records}</strong></div></div></section></div><section class="panel table-panel"><div class="table-head"><div><h2>Per-test-case comparisons</h2><p class="subtle">Score deltas are candidate minus baseline.</p></div></div>${report.comparisons.length ? `<div class="table-wrap"><table><thead><tr><th>Test case</th><th>Baseline</th><th>Candidate</th><th>Delta</th><th>Change</th><th>Links</th></tr></thead><tbody>${report.comparisons.map(item => `<tr><td>${escapeHtml(shortId(item.test_case_id))}</td><td>${formatScore(item.baseline_score)} · ${badge(item.baseline_passed)}</td><td>${formatScore(item.candidate_score)} · ${badge(item.candidate_passed)}</td><td class="score" style="color:${item.score_delta >= 0 ? "var(--green)" : "var(--red)"}">${item.score_delta >= 0 ? "+" : ""}${Number(item.score_delta).toFixed(1)}</td><td><span class="badge ${item.classification === "REGRESSION" ? "fail" : item.classification === "IMPROVEMENT" ? "pass" : "neutral"}">${escapeHtml(item.classification)}</span></td><td><a class="link" href="#/evaluations/${encodeURIComponent(item.baseline_evaluation_id)}">baseline</a> · <a class="link" href="#/evaluations/${encodeURIComponent(item.candidate_evaluation_id)}">candidate</a></td></tr>`).join("")}</tbody></table></div>` : emptyState("No matched comparisons", "There are no test cases evaluated by both versions.")}</section>${report.missing_results?.length ? `<section class="panel table-panel" style="margin-top:16px"><div class="table-head"><div><h2>Missing comparisons</h2><p class="subtle">These records are intentionally excluded from regression counts.</p></div></div><div class="table-wrap"><table><thead><tr><th>Test case</th><th>Classification</th><th>Available evaluation</th></tr></thead><tbody>${report.missing_results.map(item => `<tr><td>${escapeHtml(shortId(item.test_case_id))}</td><td><span class="badge warn">${escapeHtml(item.classification)}</span></td><td>${escapeHtml(shortId(item.baseline_evaluation_id || item.candidate_evaluation_id || "—"))}</td></tr>`).join("")}</tbody></table></div></section>` : ""}`;
}

async function submitRegression(event) {
  event.preventDefault();
  const form = event.target;
  const baseline = form.elements.baseline.value;
  const candidate = form.elements.candidate.value;
  if (baseline === candidate) { showToast("Baseline and candidate must be different."); return; }
  try {
    const response = await fetch("/api/v1/regressions", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ baseline_version: baseline, candidate_version: candidate, score_change_threshold: Number(form.elements.threshold.value) }) });
    const report = response.ok ? await response.json() : Promise.reject(new Error((await response.json()).detail || "Could not create report"));
    await loadData();
    location.hash = `#/regressions/${encodeURIComponent(report.report_id)}`;
  } catch (error) { showToast(error.message); }
}

function batchForm() {
  return `<section class="panel" style="margin-bottom:16px"><div class="panel-header"><div><h2>Run batch evaluation</h2><p>Replay every loaded golden case through the existing runner.</p></div></div><form id="batch-form" class="filters"><select class="filter-control" name="version"><option value="v1">Agent V1</option><option value="v2" selected>Agent V2</option></select><button class="button" type="submit">Run batch <span>→</span></button></form></section>`;
}

function batchesPage() {
  return `${pageHeading("A17 / Batches", "Batch evaluations", "CI-style summaries for complete or selected evaluation runs.")}${batchForm()}<section class="panel table-panel"><div class="table-head"><div><h2>Saved batches</h2><p class="subtle">Unknown LLM costs are shown separately from zero cost.</p></div></div>${state.batches.length ? `<div class="table-wrap"><table><thead><tr><th>Batch</th><th>Version</th><th>Total</th><th>Passed</th><th>Failed</th><th>Errors</th><th>Pass rate</th><th>Duration</th></tr></thead><tbody>${state.batches.map(item => `<tr><td><a href="#/batches/${encodeURIComponent(item.batch_id)}">${escapeHtml(shortId(item.batch_id))}</a></td><td>${escapeHtml(item.agent_version)}</td><td>${item.total_scenarios}</td><td>${item.passed}</td><td>${item.failed}</td><td>${item.execution_errors + item.evaluation_errors}</td><td>${Number(item.pass_rate).toFixed(1)}%</td><td>${Number(item.duration_ms).toFixed(1)} ms</td></tr>`).join("")}</tbody></table></div>` : emptyState("No batch evaluations yet", "Run a batch to create a persisted CI report.")}</section>`;
}

function batchDetail(id) {
  const batch = state.batches.find(item => item.batch_id === id);
  if (!batch) return errorState("Batch not found", "The requested batch is not in the loaded dataset.");
  return `${pageHeading("A17 / Batch", "Batch evaluation detail", `${shortId(batch.batch_id)} · ${batch.agent_version}`, `<a class="button secondary" href="#/batches">All batches →</a>`)}<div class="summary-strip"><div class="summary-cell"><span>CI exit code</span><strong>${batch.ci_exit_code}</strong></div><div class="summary-cell"><span>Pass rate</span><strong>${Number(batch.pass_rate).toFixed(1)}%</strong></div><div class="summary-cell"><span>Average score</span><strong>${formatScore(batch.average_score)}</strong></div><div class="summary-cell"><span>Duration</span><strong>${Number(batch.duration_ms).toFixed(1)} ms</strong></div></div><div class="dashboard-grid"><section class="panel"><h2>Outcome</h2><div class="key-value"><div><span>Total scenarios</span><strong>${batch.total_scenarios}</strong></div><div><span>Passed</span><strong>${batch.passed}</strong></div><div><span>Failed</span><strong>${batch.failed}</strong></div><div><span>Execution errors</span><strong>${batch.execution_errors}</strong></div><div><span>Evaluation errors</span><strong>${batch.evaluation_errors}</strong></div></div></section><section class="panel"><h2>Cost and latency</h2><div class="key-value"><div><span>Known cost</span><strong>${batch.total_known_cost === null ? "Unknown" : batch.total_known_cost}</strong></div><div><span>Known-cost evaluations</span><strong>${batch.evaluations_with_known_cost}</strong></div><div><span>Unavailable-cost evaluations</span><strong>${batch.evaluations_with_unavailable_cost}</strong></div><div><span>Total tokens</span><strong>${batch.total_tokens ?? "Unknown"}</strong></div><div><span>Average scenario time</span><strong>${batch.average_scenario_duration_ms === null ? "—" : `${Number(batch.average_scenario_duration_ms).toFixed(1)} ms`}</strong></div></div></section></div><section class="panel table-panel" style="margin-top:16px"><div class="table-wrap"><table><thead><tr><th>Test case</th><th>Outcome</th><th>Score</th><th>Execution</th><th>Evaluation</th><th>Total time</th></tr></thead><tbody>${batch.results.map(item => `<tr><td>${escapeHtml(shortId(item.test_case_id))}</td><td><span class="badge ${item.outcome === "passed" ? "pass" : item.outcome === "failed" ? "fail" : "warn"}">${escapeHtml(item.outcome)}</span></td><td>${formatScore(item.score)}</td><td>${item.execution_id ? `<a class="link" href="#/runs/${encodeURIComponent(item.execution_id)}">open</a>` : "—"}</td><td>${item.evaluation_id ? `<a class="link" href="#/evaluations/${encodeURIComponent(item.evaluation_id)}">open</a>` : "—"}</td><td>${Number(item.total_scenario_duration_ms).toFixed(1)} ms</td></tr>`).join("")}</tbody></table></div></section>`;
}

function flakyForm() {
  return `<section class="panel" style="margin-bottom:16px"><div class="panel-header"><div><h2>Repeat a test</h2><p>Runs the same scenario repeatedly and records every attempt.</p></div></div><form id="flaky-form" class="filters"><input class="filter-control" name="testCaseId" placeholder="Test case ID" required /><select class="filter-control" name="version"><option value="v1">Agent V1</option><option value="v2">Agent V2</option></select><input class="filter-control" name="repeatCount" type="number" min="2" max="20" value="3" aria-label="Repeat count" /><button class="button" type="submit">Repeat test <span>→</span></button></form></section>`;
}

function flakyTestsPage() {
  return `${pageHeading("A17 / Reliability", "Flaky tests", "A test is flaky only when its evaluated pass/fail outcome changes between attempts.")}${flakyForm()}<section class="panel table-panel"><div class="table-head"><div><h2>Saved repeat groups</h2><p class="subtle">Consistent failures are not labelled flaky.</p></div></div>${state.flakyTests.length ? `<div class="table-wrap"><table><thead><tr><th>Group</th><th>Test case</th><th>Version</th><th>Attempts</th><th>Pass rate</th><th>Score variation</th><th>Status</th></tr></thead><tbody>${state.flakyTests.map(item => `<tr><td><a href="#/flaky-tests/${encodeURIComponent(item.group_id)}">${escapeHtml(shortId(item.group_id))}</a></td><td>${escapeHtml(shortId(item.test_case_id))}</td><td>${escapeHtml(item.agent_version)}</td><td>${item.repeat_count}</td><td>${Number(item.pass_rate).toFixed(1)}%</td><td>${item.score_variation === null ? "—" : item.score_variation}</td><td><span class="badge ${item.status === "FLAKY" ? "warn" : item.status === "CONSISTENT_PASS" ? "pass" : "fail"}">${escapeHtml(item.status)}</span></td></tr>`).join("")}</tbody></table></div>` : emptyState("No repeat groups yet", "Repeat a test to inspect reliability.")}</section>`;
}

function flakyDetail(id) {
  const item = state.flakyTests.find(entry => entry.group_id === id);
  if (!item) return errorState("Repeat group not found", "The requested repeat group is not in the loaded dataset.");
  return `${pageHeading("A17 / Reliability", "Repeat-run detail", `${shortId(item.group_id)} · ${item.test_case_id}`, `<a class="button secondary" href="#/flaky-tests">All repeat groups →</a>`)}<div class="summary-strip"><div class="summary-cell"><span>Status</span><strong>${escapeHtml(item.status)}</strong></div><div class="summary-cell"><span>Pass rate</span><strong>${Number(item.pass_rate).toFixed(1)}%</strong></div><div class="summary-cell"><span>Score variation</span><strong>${item.score_variation === null ? "—" : item.score_variation}</strong></div><div class="summary-cell"><span>Execution errors</span><strong>${item.execution_errors}</strong></div></div><section class="panel table-panel"><div class="table-wrap"><table><thead><tr><th>Attempt</th><th>Outcome</th><th>Score</th><th>Execution</th><th>Evaluation</th><th>Duration</th></tr></thead><tbody>${item.attempts.map(attempt => `<tr><td>${attempt.attempt_number}</td><td>${escapeHtml(attempt.outcome)}</td><td>${formatScore(attempt.score)}</td><td>${attempt.execution_id ? `<a class="link" href="#/runs/${encodeURIComponent(attempt.execution_id)}">open</a>` : "—"}</td><td>${attempt.evaluation_id ? `<a class="link" href="#/evaluations/${encodeURIComponent(attempt.evaluation_id)}">open</a>` : "—"}</td><td>${Number(attempt.duration_ms).toFixed(1)} ms</td></tr>`).join("")}</tbody></table></div></section>`;
}

function failureAnalysisPage() {
  const failed = state.evaluations.filter(item => !item.passed);
  const ruleCounts = {};
  const severityCounts = {};
  const flowCounts = {};
  failed.forEach(item => {
    const testCase = caseById(item.test_case_id);
    const trace = state.traces.find(entry => entry.trace_id === testCase?.source_trace_id);
    const flow = trace?.flow_type || "unknown";
    flowCounts[flow] = (flowCounts[flow] || 0) + 1;
    (item.rule_results || []).filter(rule => !rule.passed).forEach(rule => {
      ruleCounts[rule.rule_name] = (ruleCounts[rule.rule_name] || 0) + 1;
      severityCounts[rule.severity] = (severityCounts[rule.severity] || 0) + 1;
    });
  });
  const rows = failed.slice(0, 100).map(item => {
    const failedRules = (item.rule_results || []).filter(rule => !rule.passed);
    return `<tr><td>${escapeHtml(shortId(item.test_case_id))}</td><td>${escapeHtml(caseById(item.test_case_id)?.name || "—")}</td><td>${escapeHtml(item.agent_version)}</td><td>${formatScore(item.overall_score)}</td><td>${failedRules.map(rule => `<span class="badge ${rule.severity === "critical" ? "fail" : "warn"}" style="margin:2px">${escapeHtml(rule.rule_name)}</span>`).join("")}</td><td><a class="link" href="#/evaluations/${encodeURIComponent(item.evaluation_id)}">evaluation</a> · <a class="link" href="#/runs/${encodeURIComponent(item.execution_id)}">trace</a></td></tr>`;
  }).join("");
  const countList = values => Object.entries(values).sort((a, b) => b[1] - a[1]).map(([key, value]) => `<div class="key-value"><div><span>${escapeHtml(key)}</span><strong>${value}</strong></div></div>`).join("") || `<span class="empty-evidence">None.</span>`;
  return `${pageHeading("A17 / Audit", "Failure analysis", "Evidence-backed failure patterns from persisted evaluations.")}<div class="dashboard-grid"><section class="panel"><h2>Failures by rule</h2>${countList(ruleCounts)}</section><section class="panel"><h2>Failures by severity</h2>${countList(severityCounts)}<h2 style="margin-top:24px">Failures by flow</h2>${countList(flowCounts)}</section></div><section class="panel table-panel" style="margin-top:16px"><div class="table-head"><div><h2>${failed.length} failed evaluations</h2><p class="subtle">Open the linked evaluation to inspect evidence and the execution trace.</p></div></div>${rows ? `<div class="table-wrap"><table><thead><tr><th>Test case</th><th>Scenario</th><th>Version</th><th>Score</th><th>Failed rules</th><th>Evidence</th></tr></thead><tbody>${rows}</tbody></table></div>` : emptyState("No failures", "No failed persisted evaluations are currently loaded.")}</section>`;
}

async function submitBatch(event) {
  event.preventDefault();
  try {
    await fetch("/api/v1/batches", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ agent_version: event.target.elements.version.value }) }).then(async response => { if (!response.ok) throw new Error((await response.json()).detail || "Could not run batch"); return response.json(); });
    await loadData();
    location.hash = "#/batches";
  } catch (error) { showToast(error.message); }
}

async function submitFlaky(event) {
  event.preventDefault();
  try {
    const payload = { test_case_id: event.target.elements.testCaseId.value, agent_version: event.target.elements.version.value, repeat_count: Number(event.target.elements.repeatCount.value) };
    const report = await fetch("/api/v1/flaky-tests", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }).then(async response => { if (!response.ok) throw new Error((await response.json()).detail || "Could not repeat test"); return response.json(); });
    await loadData();
    location.hash = `#/flaky-tests/${encodeURIComponent(report.group_id)}`;
  } catch (error) { showToast(error.message); }
}

function showToast(message) { toast.textContent = message; toast.classList.add("visible"); setTimeout(() => toast.classList.remove("visible"), 2400); }

function errorState(title, text) { return `${pageHeading("A17 / Not found", title, text)}${emptyState(title, text)}`; }

function parseRoute() {
  const parts = (location.hash.replace(/^#\/?/, "") || "").split("/").filter(Boolean);
  const rawName = parts[0] || "overview";
  const id = parts[1] ? decodeURIComponent(parts[1]) : null;
  const detailNames = { evaluations: "evaluation", runs: "run", "test-cases": "test-case", regressions: "regression", batches: "batch", "flaky-tests": "flaky-test" };
  return { name: id && detailNames[rawName] ? detailNames[rawName] : rawName, id };
}

function render() {
  if (state.loading) { app.innerHTML = `<div class="loading-state"><div class="spinner"></div><p>Loading assurance data…</p></div>`; return; }
  if (state.error) { app.innerHTML = `<div class="error-state"><div><h2>Could not load the dashboard</h2><p>${escapeHtml(state.error)}</p><button class="button" onclick="loadData()">Try again</button></div></div>`; return; }
  const route = parseRoute();
  const titles = { overview: "Overview", evaluations: "Evaluations", executions: "Executions", "test-cases": "Test cases", comparison: "Version comparison", regressions: "Regression reports", batches: "Batch evaluations", "flaky-tests": "Flaky tests", "failure-analysis": "Failure analysis" };
  const active = route.name === "evaluation" ? "evaluations" : route.name === "run" ? "executions" : route.name === "test-case" ? "test-cases" : route.name === "regression" ? "regressions" : route.name === "batch" ? "batches" : route.name === "flaky-test" ? "flaky-tests" : route.name;
  document.querySelectorAll("[data-nav]").forEach(link => link.classList.toggle("active", link.dataset.nav === active));
  breadcrumb.innerHTML = `${escapeHtml(titles[active] || "Detail")} <span>/</span> ${escapeHtml(route.id ? "Record detail" : "Assurance overview")}`;
  if (route.name === "evaluation") app.innerHTML = evaluationDetail(route.id);
  else if (route.name === "run") app.innerHTML = runDetail(route.id);
  else if (route.name === "test-case") app.innerHTML = testCaseDetail(route.id);
  else if (route.name === "evaluations") app.innerHTML = evaluationsPage();
  else if (route.name === "executions") app.innerHTML = executionsPage();
  else if (route.name === "test-cases") app.innerHTML = testCasesPage();
  else if (route.name === "comparison") app.innerHTML = comparisonPage();
  else if (route.name === "regressions") app.innerHTML = regressionsPage();
  else if (route.name === "regression") app.innerHTML = regressionDetail(route.id);
  else if (route.name === "batches") app.innerHTML = batchesPage();
  else if (route.name === "batch") app.innerHTML = batchDetail(route.id);
  else if (route.name === "flaky-tests") app.innerHTML = flakyTestsPage();
  else if (route.name === "flaky-test") app.innerHTML = flakyDetail(route.id);
  else if (route.name === "failure-analysis") app.innerHTML = failureAnalysisPage();
  else app.innerHTML = overview();
  document.querySelectorAll("[data-filter]").forEach(control => control.addEventListener("change", event => { state.evalFilters[event.target.dataset.filter] = event.target.value; render(); }));
  const regressionFormElement = document.getElementById("regression-form");
  if (regressionFormElement) regressionFormElement.addEventListener("submit", submitRegression);
  const batchFormElement = document.getElementById("batch-form");
  if (batchFormElement) batchFormElement.addEventListener("submit", submitBatch);
  const flakyFormElement = document.getElementById("flaky-form");
  if (flakyFormElement) flakyFormElement.addEventListener("submit", submitFlaky);
}

document.getElementById("refresh-button").addEventListener("click", () => { toast.textContent = "Refreshing data…"; toast.classList.add("visible"); loadData().finally(() => setTimeout(() => toast.classList.remove("visible"), 900)); });
document.getElementById("mobile-menu").addEventListener("click", () => document.getElementById("sidebar").classList.toggle("open"));
window.addEventListener("hashchange", render);
window.addEventListener("load", loadData);
