"use strict";

const $ = (id) => document.getElementById(id);
const visible = (id, show) => { $(id).hidden = !show; };
const fmt = (value) => value.toLocaleString("en-US");
const code = (id) => "ISS-" + String(id).padStart(3, "0");
const esc = (text) => String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
const icon = (name) => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
const badge = (status) => `<span class="badge ${status}">${status}</span>`;
const timestamp = (value) => value.replace("T", " ").replace(".000000Z", "").replace("Z", "");
const date = (value) => new Date(value).toLocaleDateString("en-GB", {
  month: "short", day: "numeric", year: "numeric", timeZone: "UTC"
});
const statuses = ["all", "new", "ongoing", "back", "quiet"];
let state = {files: [], issues: [], week: 0};
let filter = "all", selectedFile, selectedIssue, lastScroll = 0;
let viewVersion = 0;

function showError(error) {
  $("notice").textContent = error.message;
  visible("notice", true);
  window.scrollTo(0, 0);
}

async function api(url, body) {
  const options = body === undefined ? {} : {method: "POST", body, headers: {"X-Triage": "1"}};
  const response = await fetch("/api/" + url, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  visible("notice", false);
  return result;
}

async function load(week) {
  const version = ++viewVersion;
  const data = await api(week ? "state?week=" + week : "state");
  if (version !== viewVersion) return;
  state = data;
  selectedIssue = null;
  visible("detail", false);
  visible("welcome", !data.week);
  visible("overview", Boolean(data.week));
  $("clear").disabled = !data.week;
  $("query").value = "";
  filter = "all";
  window.scrollTo(0, 0);
  if (!data.week) return;
  const file = data.files[data.week - 1];
  $("weeks").innerHTML = data.files.map(f =>
    `<option value="${f.week}">Week ${f.week}</option>`).join("");
  $("weeks").value = data.week;
  $("filename").textContent = file.filename;
  $("add").querySelector("span").textContent = "Import week " + (data.files.length + 1);
  for (const id of ["added", "duplicates", "invalid"]) $(id).textContent = fmt(file[id]);
  $("coverage").textContent = `Totals include all imports through week ${state.week}. Reports without a user ID count towards reports only.`;
  renderList();
}

function renderList() {
  const q = $("query").value.trim().toLowerCase();
  const matches = state.issues.filter(x =>
    [code(x.id), x.title, x.reason, ...x.sites, ...x.releases].join(" ").toLowerCase().includes(q));
  $("filters").innerHTML = statuses.map(s => {
    const n = s === "all" ? matches.length : matches.filter(x => x.status === s).length;
    return `<button data-filter="${s}" aria-pressed="${s === filter}">${s === "all" ? "All issues" : s} <span>${n}</span></button>`;
  }).join("");
  const rows = matches.filter(x => filter === "all" || x.status === filter);
  const max = state.issues[0]?.users_now || 1;
  $("rows").innerHTML = rows.map(x => {
    const [site, ...rest] = x.title.split(" · ");
    return `<tr data-issue="${x.id}">
      <td><button class="issue-link" title="${esc(x.title)}"><b>${esc(site)}</b>
        <span><code>${code(x.id)}</code><span class="divider">·</span>${esc(rest.join(" · "))}</span></button></td>
      <td>${badge(x.status)}</td>
      <td><div class="reach"><progress aria-label="Users affected" max="${max}" value="${x.users_now}"></progress>${fmt(x.users_now)}</div></td>
      <td class="num">${fmt(x.users)}</td><td class="num">${fmt(x.reports)}</td>
      <td class="date" title="${timestamp(x.last_seen)} UTC">${date(x.last_seen)}</td><td>${icon("next")}</td></tr>`;
  }).join("");
  visible("no-results", !rows.length);
  if (!state.issues.length) $("no-results").textContent = "No valid reports have been imported yet.";
  else $("no-results").textContent = "No matching issues. Try another status or search.";
}

function renderIssue(x, history) {
  const [site, ...rest] = x.title.split(" · ");
  const meta = (label, value) => `<div><small>${label}</small><strong>${value}</strong></div>`;
  $("issue-info").innerHTML = `
    <div class="issue-heading"><code>${code(x.id)}</code>${badge(x.status)}<span>Through week ${state.week}</span></div>
    <h1>${esc(site)}</h1><p class="sub">${esc(rest.join(" · "))}</p>
    ${x.sites.length > 1 ? '<p class="variants">Also seen at ' +
      x.sites.slice(1).map(s => '<code>' + esc(s) + '</code>').join(' ') + '</p>' : ""}
    <div class="panel detail-stats">
      ${meta("Total reports", fmt(x.reports))}${meta("Total users", fmt(x.users))}
      ${meta("First seen · UTC", timestamp(x.first_seen))}${meta("Last seen · UTC", timestamp(x.last_seen))}
      ${meta("Affected releases", x.releases.map(r => `<code>${esc(r)}</code>`).join(" "))}
    </div>
    <h2>Weekly history</h2>
    <div class="history">${history.map(entry => `
      <div class="panel period ${entry.week === state.week ? "latest" : ""}">
        <div class="row"><b>Week ${entry.week}</b>${badge(entry.status)}</div>
        <p>${fmt(entry.users)} users · ${fmt(entry.reports)} reports · ${fmt(entry.crashes)} crashes</p>
      </div>`).join("")}</div>`;
  $("reports").textContent = "All reports (" + fmt(x.reports) + ")";
}

async function renderTrace(target, report) {
  const data = await api("trace?id=" + encodeURIComponent(report.id));
  if (!target.isConnected) return;
  target.innerHTML = `<div class="trace">
      <div class="trace-meta"><code>${esc(report.id)}</code>
      <span>Week ${report.week}</span><span>${timestamp(report.time)} UTC</span>
      <span>Release ${esc(report.release)}</span><span>${esc(report.device)}</span>
      <span>${esc(report.user || "No user ID")}</span>
      <b>${report.crashed ? "Crashed" : "Caught"}</b></div><pre></pre></div>`;
  target.querySelector("pre").textContent = data.trace;
}

async function inspect(tab, page = 0) {
  const version = ++viewVersion;
  const x = selectedIssue;
  const data = await api(`issue?id=${x.id}&week=${state.week}&page=${page}`);
  if (version !== viewVersion) return;
  renderIssue(x, data.history);
  for (const id of ["sample", "reports"]) $(id).setAttribute("aria-pressed", id === tab);
  if (tab === "sample") {
    $("inspect").innerHTML = '<div id="example"></div>';
    await renderTrace($("example"), data.reports[0]);
    return;
  }
  $("inspect").innerHTML = `
    <div class="panel table-scroll"><table class="report-table">
    <thead><tr><th>Report ID</th><th>Week</th><th>Time (UTC)</th><th>User</th><th>Device</th><th>Release</th><th>Outcome</th><th></th></tr></thead>
    <tbody>${data.reports.map((r, i) => `<tr data-row="${i}"><td><button class="report-link">${esc(r.id)}</button></td>
      <td>${r.week}</td><td>${timestamp(r.time)}</td><td>${esc(r.user || "No user ID")}</td>
      <td>${esc(r.device)}</td><td>${esc(r.release)}</td>
      <td>${r.crashed ? "Crashed" : "Caught"}</td><td>${icon("next")}</td></tr>`).join("")}</tbody></table></div>
    <div class="pager"><span>${fmt(page*20+1)}–${fmt(page*20+data.reports.length)} of ${fmt(x.reports)}</span>
      <button class="secondary" id="older" ${page ? "" : "disabled"}>Previous</button>
      <button class="secondary" id="newer" ${(page+1)*20 >= x.reports ? "disabled" : ""}>Next</button></div>`;
  $("inspect").querySelector("tbody").onclick = (event) => {
    const row = event.target.closest("tr");
    if (!row) return;
    $("report-info").innerHTML = '<div id="current-trace"></div>';
    $("report-box").showModal();
    renderTrace($("current-trace"), data.reports[+row.dataset.row]).catch(showError);
  };
  const move = (n) => inspect("reports", n).then(() =>
    $("detail-tabs").scrollIntoView({block: "start"})).catch(showError);
  $("older").onclick = () => move(page - 1);
  $("newer").onclick = () => move(page + 1);
}

function selectFile(file) {
  if (!file || document.querySelector("dialog[open]")) return;
  selectedFile = file;
  const week = state.files.length + 1;
  $("chosen").textContent = file.name;
  $("size").textContent = file.size < 1000000 ? Math.ceil(file.size/1000) + " KB" : (file.size/1000000).toFixed(1) + " MB";
  $("hint").textContent = week === 1 ? "This file starts your issue history." :
    `This will append week ${week} after week ${week-1}. A repeated file still counts as a new week.`;
  $("confirm").textContent = "Import week " + week;
  $("import-box").showModal();
}

$("input").onchange = () => {
  selectFile($("input").files[0]);
  $("input").value = "";
};
$("start").onclick = $("add").onclick = () => $("input").click();
window.ondragover = (e) => e.preventDefault();
window.ondrop = (e) => {
  e.preventDefault();
  if (e.dataTransfer.files.length > 1) showError(new Error("Drop one weekly file at a time."));
  else selectFile(e.dataTransfer.files[0]);
};
$("import-box").oncancel = (e) => { if ($("confirm").disabled) e.preventDefault(); };
$("confirm").onclick = async () => {
  $("confirm").disabled = $("cancel").disabled = true;
  $("confirm").textContent = "Processing…";
  try {
    await api("import?name=" + encodeURIComponent(selectedFile.name), selectedFile);
    await load();
  } catch (error) {
    showError(error);
  } finally {
    $("confirm").disabled = $("cancel").disabled = false;
    $("import-box").close();
    selectedFile = null;
  }
};
$("weeks").onchange = () => load(+$("weeks").value).catch(showError);
$("query").oninput = renderList;
$("filters").onclick = (event) => {
  const button = event.target.closest("button");
  if (button) {
    filter = button.dataset.filter;
    renderList();
    $("filters").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
  }
};
$("rows").onclick = async (event) => {
  const row = event.target.closest("tr");
  if (!row) return;
  selectedIssue = state.issues.find(x => x.id === +row.dataset.issue);
  lastScroll = window.scrollY;
  try {
    await inspect("sample");
    visible("overview", false);
    visible("detail", true);
    window.scrollTo(0, 0);
  } catch (error) { showError(error); }
};
$("sample").onclick = () => inspect("sample").catch(showError);
$("reports").onclick = () => inspect("reports").catch(showError);
$("back").onclick = () => {
  viewVersion++;
  visible("detail", false);
  visible("overview", true);
  window.scrollTo(0, lastScroll);
};
$("clear").onclick = () => $("reset-box").showModal();
$("confirm-reset").onclick = async () => {
  $("reset-box").close();
  try {
    await api("reset", "");
    await load();
  } catch (error) { showError(error); }
};
load().catch(showError);
